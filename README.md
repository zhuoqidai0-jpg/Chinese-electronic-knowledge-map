# 项目协作指南

仓库目前处于初始化阶段，尚未包含可运行的代码。可以在 [Issues](https://github.com/zhuoqidai0-jpg/-/issues) 讨论需求，也可以在 [Pull requests](https://github.com/zhuoqidai0-jpg/-/pulls) 查看和评审改动。

## 在本地开始

有写入权限的协作者可以直接克隆仓库，并从 `main` 创建工作分支。下面以修改文档为例。

```bash
git clone https://github.com/zhuoqidai0-jpg/-.git project
cd project
git switch -c docs/update-readme
```

如果没有写入权限，请先 [Fork 仓库](https://github.com/zhuoqidai0-jpg/-/fork)，再用自己仓库的地址替换上面的克隆地址。

## 提交改动

编辑 `README.md` 后，先检查差异，再提交并推送工作分支。

```bash
git diff -- README.md
git add README.md
git commit -m "docs: 更新协作说明"
git push -u origin docs/update-readme
```

在 GitHub 上[新建 Pull Request](https://github.com/zhuoqidai0-jpg/-/compare)，将目标分支设为本仓库的 `main`。在描述中写明修改原因、具体改动和验证方式。若改动涉及已有 Issue，可在描述中引用对应编号。

## 许可证

本项目采用 [MIT 许可证](./LICENSE)。
