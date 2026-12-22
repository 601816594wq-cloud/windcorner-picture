# Windcorner 图片、音乐和视频拖拽上传工具

这个小工具把拖入的媒体文件上传到 `601816594wq-cloud/windcorner-picture`，然后在原文件所在文件夹生成 `windcorner-links-时间.txt`。

## 使用方法

1. 电脑安装 Python 3。安装时勾选 **Add Python to PATH**。
2. 把一个或多个图片、音乐或视频文件拖到 `拖拽上传.bat` 上。
3. 第一次运行时输入 GitHub Fine-grained Personal Access Token。
4. 脚本会显示每个文件的链接，并在原文件夹生成文本链接清单。

脚本支持直接拖入文件夹，会递归查找媒体文件。支持常见图片、音频和视频格式。

## Token 权限

建议在 GitHub 创建 Fine-grained Personal Access Token，只选择仓库 `windcorner-picture`，Repository permissions 只开启 **Contents: Read and write**。Token 只保存在本机的 `%APPDATA%\WindcornerPicture\config.json`，不会写入这个仓库。

## 链接形式

上传路径会按批次放在 `uploads/年月日-时间/文件名` 下，链接使用：

```text
https://cdn.jsdelivr.net/gh/601816594wq-cloud/windcorner-picture@main/uploads/...
```

中国大陆访问速度取决于网络和 CDN 状态。jsDelivr 不属于 GitHub 官方服务，链接失效或变慢时，可以把脚本中的 `make_cdn_url` 改成 GitHub raw 链接。

## 文件限制

这是 GitHub 版本，脚本把单个文件限制在 95 MiB 以内，为 GitHub Contents API 预留安全余量。大视频不适合上传到 GitHub，后续可以换成腾讯云 COS 版本。
