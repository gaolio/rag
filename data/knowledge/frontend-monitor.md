# 前端错误监控系统

## 1. 系统介绍

前端错误监控系统用于采集线上前端应用的异常，
帮助研发团队快速发现和定位线上问题。

## 2. 错误采集

前端 SDK 负责采集以下异常：

- JavaScript Runtime Error
- Promise Rejection
- Resource Loading Error
- API Request Error

采集后，通过 HTTP POST 请求发送到错误采集服务。

## 3. 错误上报

错误上报内容包括：

- 错误类型
- 错误信息
- 错误堆栈
- 页面 URL
- 浏览器信息
- 用户标识
- 发生时间