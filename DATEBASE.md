# LogiWise 数据库五张核心表设计说明

## 一、整体设计

LogiWise 是一个面向快递公司的 AI 知识管理与问答平台。

数据库使用 PostgreSQL，负责保存知识库、分类、文档信息、文档版本和文档切片等业务数据。

向量检索使用 Qdrant，负责保存文档切片对应的 Dense 向量、Sparse 向量及检索所需的 Payload。

**核心原则：PostgreSQL 是业务数据的主要来源，Qdrant 是向量检索的数据存储。**

### 五张表分别负责什么

| 表名 | 中文名称 | 主要作用 |
|---|---|---|
| `knowledge_bases` | 知识库表 | 管理不同的知识库 |
| `knowledge_categories` | 知识库分类表 | 管理知识库下的业务分类 |
| `documents` | 文档主表 | 管理上传的文档及其基本信息 |
| `document_versions` | 文档版本表 | 管理文档每次更新产生的版本 |
| `document_chunks` | 文档切片表 | 保存文档拆分后的文本片段 |

整体关系：

```text
knowledge_bases
    │
    │ 1 对多
    ▼
knowledge_categories
    │
    │ 分类可以包含多个子分类
    │
    ▼
documents
    │
    │ 1 对多
    ▼
document_versions
    │
    │ 1 对多
    ▼
document_chunks
```

补充：`documents` 也直接关联 `knowledge_bases` 和 `knowledge_categories`，并不是只能通过分类找到文档。

---

## 二、knowledge_bases：知识库表

### 1. 表的作用

用于管理系统中的知识库。

例如快递公司可以建立：

- 快递运营知识库
- 员工培训知识库
- 客户服务知识库
- 财务管理知识库

每个知识库可以拥有自己的分类和文档。

### 2. 字段说明

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | 主键 | 知识库唯一 ID |
| `name` | String(255) | 知识库名称 |
| `description` | Text | 知识库描述 |
| `is_active` | Boolean | 是否启用 |
| `created_at` | DateTime | 创建时间 |
| `updated_at` | DateTime | 最后更新时间 |

### 3. 业务示例

假设创建一个快递运营知识库：

| id | name | description | is_active |
|---|---|---|---|
| 1 | 快递运营知识库 | 存放快递日常运营相关制度和流程 | true |
| 2 | 员工培训知识库 | 存放员工培训资料 | true |

### 4. 需要理解的地方

知识库相当于一个大的资料容器。

后续用户进行 AI 问答时，可以指定在哪个知识库中搜索，避免不同知识库的资料混在一起。

---

## 三、knowledge_categories：知识库分类表

### 1. 表的作用

用于管理知识库下面的分类。

例如快递运营知识库可以划分为：

```text
快递运营知识库
    │
    ├── 收件揽收
    │      ├── 上门取件
    │      └── 揽收规范
    │
    ├── 仓储管理
    │      ├── 入库管理
    │      └── 出库管理
    │
    ├── 分拣中转
    │
    ├── 运输配送
    │
    └── 异常件处理
```

### 2. 字段说明

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | 主键 | 分类唯一 ID |
| `knowledge_base_id` | 外键 | 所属知识库 ID，关联 `knowledge_bases.id` |
| `parent_id` | 外键，可为空 | 父级分类 ID，关联本表的 `id` |
| `name` | String(255) | 分类名称 |
| `description` | Text | 分类描述 |
| `sort_order` | Integer | 分类排序 |
| `is_active` | Boolean | 是否启用 |
| `created_at` | DateTime | 创建时间 |
| `updated_at` | DateTime | 最后更新时间 |

### 3. 重点理解：parent_id

`parent_id` 是一个自关联外键。

它指向的不是其他表，而是 **knowledge_categories 自己这张表**。

例如：

| id | name | parent_id |
|---|---|---|
| 1 | 仓储管理 | NULL |
| 2 | 入库管理 | 1 |
| 3 | 出库管理 | 1 |
| 4 | 运输配送 | NULL |

解释：

- 仓储管理的 `parent_id` 是 NULL，说明它是一级分类。
- 入库管理的 `parent_id` 是 1，说明它的父级分类是仓储管理。
- 出库管理的 `parent_id` 是 1，说明它的父级分类也是仓储管理。

通过这种方式，可以实现无限层级的分类结构（实际开发中仍应限制合理层级）。

### 4. 两个外键有什么区别？

| 字段 | 指向哪张表 | 作用 |
|---|---|---|
| `knowledge_base_id` | `knowledge_bases.id` | 确定分类属于哪个知识库 |
| `parent_id` | `knowledge_categories.id` | 确定当前分类的上级分类 |

注意：`parent_id` 为 NULL 并不代表没有所属知识库，只代表它没有父级分类。

---

## 四、documents：文档主表

### 1. 表的作用

用于管理用户上传的原始文档及其基本信息。

例如用户上传：

- 快递员收件操作规范.pdf
- 仓库入库管理制度.docx
- 快递异常件处理流程.md
- 客户投诉处理规范.pdf

每上传一份文档，就会在 `documents` 中产生一条记录。

### 2. 字段说明

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | 主键 | 文档唯一 ID |
| `knowledge_base_id` | 外键 | 所属知识库 ID |
| `category_id` | 外键，可为空 | 所属分类 ID |
| `title` | String(255) | 文档标题 |
| `original_filename` | String(255) | 用户上传时的原始文件名 |
| `file_extension` | String(20) | 文件扩展名，例如 pdf、docx、md |
| `mime_type` | String(100)，可为空 | 文件 MIME 类型 |
| `file_size` | BigInteger | 原始文件大小 |
| `file_hash` | String(64) | 文件内容哈希，用于识别重复文件 |
| `storage_key` | String(500) | 原始文件存储位置标识 |
| `document_type` | String(50)，可为空 | 文档类型 |
| `applicable_roles` | Text，可为空 | 适用岗位，例如 courier、warehouse_staff |
| `current_version` | Integer | 当前版本号，默认 1 |
| `status` | String(30) | 文档处理状态 |
| `error_message` | Text，可为空 | 文档处理失败时的错误信息 |
| `is_active` | Boolean | 是否启用 |
| `created_at` | DateTime | 创建时间 |
| `updated_at` | DateTime | 最后更新时间 |

### 3. 重点字段解释

**file_hash**

文件哈希值，用于判断两个文件的内容是否相同。

例如：

```text
文件 A：快递员收件规范.pdf
文件 B：快递员收件规范-副本.pdf
```

虽然文件名不同，但如果文件内容完全相同，计算出的哈希值就相同。

可以利用它识别重复上传。

**storage_key**

表示文件在文件存储系统中的位置。

例如：

```text
documents/2026/12/abc123.pdf
```

数据库只保存文件存储标识，不建议直接保存某台电脑上的绝对路径。

这样未来从本地文件系统切换到 MinIO 或 S3 时，不需要改变整个业务数据结构。

**applicable_roles**

表示文档适用于哪些岗位。

例如：

```text
courier,warehouse_staff
```

表示该文档适用于快递员和仓管员。

第一版可以使用 Text 保存，后续可以升级为 PostgreSQL JSONB 或数组类型。

**status**

文档处理状态，第一版建议使用以下状态：

| 状态 | 含义 |
|---|---|
| `pending` | 等待处理 |
| `processing` | 正在解析和向量化 |
| `completed` | 处理完成 |
| `failed` | 处理失败 |

### 4. 为什么 documents 不直接保存所有文本？

因为原始文档和拆分后的文本是两个不同概念。

例如一个 PDF 有 100 页：

- `documents` 保存这份 PDF 的基本信息。
- `document_versions` 保存它的版本信息。
- `document_chunks` 保存拆分出来的文本片段。

这样能够更好地管理文档、版本和检索内容。

---

## 五、document_versions：文档版本表

### 1. 表的作用

用于管理同一份文档的历史版本。

例如：

```text
快递员收件操作规范
    │
    ├── V1：2026 年 10 月版本
    │
    ├── V2：2026 年 11 月版本
    │
    └── V3：2026 年 12 月版本
```

每次更新文档，都可以创建一个新的版本记录。

### 2. 字段说明

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | 主键 | 文档版本唯一 ID |
| `document_id` | 外键 | 所属文档 ID，关联 `documents.id` |
| `version_number` | Integer | 版本号，例如 1、2、3 |
| `original_filename` | String(255) | 当前版本原始文件名 |
| `file_hash` | String(64) | 当前版本文件哈希 |
| `storage_key` | String(500) | 当前版本原始文件存储位置 |
| `markdown_storage_key` | String(500)，可为空 | 解析后的 Markdown 文件存储位置 |
| `file_size` | BigInteger | 当前版本文件大小 |
| `status` | String(30) | 当前版本处理状态 |
| `created_at` | DateTime | 版本创建时间 |

另外有一个重要的唯一约束：

```python
UniqueConstraint(
    "document_id",
    "version_number",
    name="uq_document_version_number"
)
```

它的意思是：

**同一份文档不能出现两个相同的版本号。**

例如：

| document_id | version_number | 是否允许 |
|---|---|---|
| 1 | 1 | 允许 |
| 1 | 2 | 允许 |
| 1 | 3 | 允许 |
| 2 | 1 | 允许 |
| 1 | 2 | 不允许，重复了 |

### 3. 为什么需要单独建立版本表？

假设用户上传了一份文档：

```text
快递员收件规范.pdf
```

第一次上传：

```text
documents.current_version = 1
```

版本表：

| id | document_id | version_number |
|---|---|---|
| 101 | 1 | 1 |

过了一段时间，用户修改了文件并重新上传。

这时候不应该直接覆盖旧文件，而是新增一条版本记录：

| id | document_id | version_number |
|---|---|---|
| 101 | 1 | 1 |
| 102 | 1 | 2 |

同时更新：

```text
documents.current_version = 2
```

这样就可以保留历史版本。

### 4. markdown_storage_key 是做什么的？

原始文件可能是 PDF、Word 或其他格式。

RAG 系统通常需要先解析文档，将内容转换成 Markdown，再进行文本切片。

例如：

```text
原始文件：
快递员收件规范.pdf

解析后：
快递员收件规范.md
```

`markdown_storage_key` 就是保存解析后 Markdown 文件的位置。

保留解析结果有利于后续重新切片、重新向量化，而不必每次都重新解析原始文件。

---

## 六、document_chunks：文档切片表

### 1. 表的作用

用于保存文档经过解析、切片之后产生的文本片段。

这是 RAG 系统非常重要的一张表。

因为用户提问时，系统不是直接把整个 PDF 交给大模型，而是先通过检索找到相关的文本片段，再将这些片段交给大模型回答。

例如原始文档：

```text
快递员收件规范

第一章：收件要求

快递员上门收件时，必须核实寄件人信息。
必须检查快递物品是否符合运输要求。
```

经过 Chunk 切片后：

```text
Chunk 0：
快递员上门收件时，必须核实寄件人信息。

Chunk 1：
必须检查快递物品是否符合运输要求。
```

每个 Chunk 都是一条数据库记录。

### 2. 字段说明

| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | 主键 | 文档切片唯一 ID |
| `document_id` | 外键 | 所属文档 ID，关联 `documents.id` |
| `version_id` | 外键 | 所属版本 ID，关联 `document_versions.id` |
| `chunk_index` | Integer | 当前切片在文档版本中的顺序 |
| `content` | Text | 切片的实际文本内容 |
| `content_hash` | String(64) | 切片内容哈希，用于识别重复内容 |
| `section_title` | String(255)，可为空 | 当前切片所属章节标题 |
| `token_count` | Integer，可为空 | 当前切片的 Token 数量 |
| `metadata_` | JSON | 切片的额外元数据，数据库列名为 `metadata` |
| `qdrant_point_id` | String(64)，可为空 | 对应 Qdrant 中的 Point ID |
| `created_at` | DateTime | 创建时间 |

另外有一个唯一约束：

```python
UniqueConstraint(
    "version_id",
    "chunk_index",
    name="uq_version_chunk_index"
)
```

意思是：

**同一个文档版本中，切片序号不能重复。**

例如：

| version_id | chunk_index | 是否允许 |
|---|---|---|
| 101 | 0 | 允许 |
| 101 | 1 | 允许 |
| 101 | 2 | 允许 |
| 102 | 0 | 允许 |
| 101 | 1 | 不允许，重复了 |

### 3. 为什么同时需要 document_id 和 version_id？

举个例子：

文档 ID 为 1，它有两个版本：

```text
documents
    id = 1
    title = 快递员收件规范

document_versions
    id = 101
    document_id = 1
    version_number = 1

    id = 102
    document_id = 1
    version_number = 2
```

切片表：

| id | document_id | version_id | chunk_index |
|---|---|---|---|
| 1 | 1 | 101 | 0 |
| 2 | 1 | 101 | 1 |
| 3 | 1 | 102 | 0 |
| 4 | 1 | 102 | 1 |

其中：

- `document_id` 可以快速知道这个切片属于哪份文档。
- `version_id` 可以知道这个切片属于哪个版本。
- `chunk_index` 可以知道它在该版本中的顺序。

这样就可以区分同一份文档不同版本产生的切片。

### 4. metadata_ 是什么？

用于存放切片的附加信息。

例如：

```json
{
  "header_1": "快递员收件规范",
  "header_2": "第一章：收件要求",
  "applicable_roles": ["courier"],
  "document_type": "operation_manual"
}
```

为什么 Python 字段叫 `metadata_`，而数据库字段叫 `metadata`？

因为 SQLAlchemy 的 Declarative Base 自身已经使用了 `metadata` 这个属性。

所以 Python 模型中使用 `metadata_`，映射到数据库列名 `metadata`，避免属性冲突。

### 5. qdrant_point_id 是什么？

每个 Chunk 在生成向量之后，都需要写入 Qdrant。

例如：

```text
PostgreSQL：

document_chunks.id = 1001
content = 快递员上门收件时，必须核实寄件人信息。

Qdrant：

point_id = abc-123
vector = 对应的 Dense / Sparse 向量
payload = document_id、version_id、content 等信息
```

`qdrant_point_id` 用于记录数据库切片和 Qdrant 向量记录之间的对应关系。

以后删除某份文档时，就可以通过文档 ID 或 Point ID 找到对应向量并清理。

---

## 七、五张表之间的完整业务关系

下面通过一次真实的文档上传过程来理解五张表。

### 第一步：创建知识库

在 `knowledge_bases` 中新增：

```text
id = 1
name = 快递运营知识库
```

### 第二步：创建分类

在 `knowledge_categories` 中新增：

```text
id = 10
knowledge_base_id = 1
name = 收件揽收
parent_id = NULL
```

### 第三步：上传文档

用户上传：

```text
快递员收件规范.pdf
```

在 `documents` 中新增：

```text
id = 100
knowledge_base_id = 1
category_id = 10
title = 快递员收件规范
current_version = 1
status = pending
```

### 第四步：创建文档版本

在 `document_versions` 中新增：

```text
id = 1001
document_id = 100
version_number = 1
status = pending
```

### 第五步：解析文档并切片

系统解析 PDF，转换成 Markdown，再切成多个 Chunk。

在 `document_chunks` 中新增：

| id | document_id | version_id | chunk_index |
|---|---|---|---|
| 2001 | 100 | 1001 | 0 |
| 2002 | 100 | 1001 | 1 |
| 2003 | 100 | 1001 | 2 |

### 第六步：生成向量并写入 Qdrant

系统使用 BGE-M3 为每个 Chunk 生成：

- Dense Vector：语义向量。
- Sparse Vector：稀疏向量。

然后写入 Qdrant，保存对应的 Point ID。

例如：

```text
document_chunks
    id = 2001
    qdrant_point_id = abc-001
```

### 第七步：更新处理状态

当所有切片和向量都成功写入后：

```text
documents.status = completed
document_versions.status = completed
```

至此，文档可以参与 RAG 检索。

---

## 八、为什么 PostgreSQL 和 Qdrant 要分开？

两者的工作不一样。

| 对比 | PostgreSQL | Qdrant |
|---|---|---|
| 主要用途 | 业务数据管理 | 向量检索 |
| 保存文档信息 | 是 | 可以通过 Payload 冗余部分信息 |
| 保存原始文件路径 | 是 | 否 |
| 保存 Chunk 原文 | 是 | 可以在 Payload 中保存 |
| 保存 Dense Vector | 否 | 是 |
| 保存 Sparse Vector | 否 | 是 |
| 文档版本管理 | 是 | 通过 Payload 辅助过滤 |
| 业务数据查询 | 适合 | 不适合替代关系数据库 |
| 语义相似度检索 | 不负责 | 是 |

**记住：PostgreSQL 管理文档，Qdrant 帮助系统找到相关文档内容。**

---

## 九、后续需要注意的数据库设计问题

目前这五张表可以作为第一版基础结构，但正式上线前还需要逐步完善：

1. **文档与分类一致性**：需要确保文档选择的分类确实属于它所在的知识库。
2. **版本与切片一致性**：需要确保 Chunk 的 `document_id` 和 `version_id` 确实对应同一份文档。
3. **版本切换**：新版本索引成功后，再切换当前版本，避免新版本失败导致旧文档不可用。
4. **删除机制**：删除文档时，需要同步清理 PostgreSQL、Qdrant 和文件存储中的数据。
5. **任务状态**：后续可以增加独立的文档处理任务表，记录解析、切片、向量化、重试等过程。
6. **索引状态**：后续可以增加更明确的版本索引状态，区分文件解析成功和向量索引成功。

---

## 十、最后总结

可以把这五张表理解成五个层次：

| 表 | 大白话理解 |
|---|---|
| `knowledge_bases` | 一个大的文件柜 |
| `knowledge_categories` | 文件柜里面的文件夹 |
| `documents` | 文件夹里面的一份文件 |
| `document_versions` | 这份文件修改过的不同版本 |
| `document_chunks` | 把文件拆开后得到的一小段一小段文字 |

整个 RAG 数据管理流程：

```text
创建知识库
    ↓
创建分类
    ↓
上传文档
    ↓
记录文档信息
    ↓
创建文档版本
    ↓
解析文件
    ↓
Markdown 转换
    ↓
Chunk 切片
    ↓
保存 Chunk 到 PostgreSQL
    ↓
BGE-M3 生成 Dense + Sparse
    ↓
写入 Qdrant
    ↓
RAG 检索和问答
```

**最重要的一点：不要把 PostgreSQL 和 Qdrant 当成两套互不相关的数据。它们共同组成了 LogiWise 的知识管理系统，PostgreSQL 管业务关系，Qdrant 管向量检索。**