#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# first-commit.sh — 初始化 git 仓库，提交所有文件，展示 GitHub 推送说明
# 用法: bash scripts/first-commit.sh
# ─────────────────────────────────────────────────────────────────────────────

set -e

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  kimi-fabao — 初始化 Git 仓库 & 首次提交"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

# ── 1. 初始化 git（如尚未初始化）────────────────────────────────────────────
if [ -d .git ] && [ -f .git/config ]; then
    echo "✅ Git 仓库已存在，跳过初始化"
else
    echo "📦 初始化 Git 仓库..."
    git init
    echo "✅ Git 仓库已初始化"
fi

# ── 2. 配置 Git（用户名/邮箱，如未设置）──────────────────────────────────────
if [ -z "$(git config user.name)" ]; then
    echo ""
    echo "⚠️  Git 用户名未设置，请输入（用于提交记录）："
    read -p "  用户名: " GIT_USER_NAME
    git config --global user.name "$GIT_USER_NAME"
fi
if [ -z "$(git config user.email)" ]; then
    echo "⚠️  Git 邮箱未设置，请输入："
    read -p "  邮箱: " GIT_USER_EMAIL
    git config --global user.email "$GIT_USER_EMAIL"
fi

# ── 3. 显示待提交文件────────────────────────────────────────────────────────
echo ""
echo "📋 待提交文件："
git status --short

echo ""
echo "📊 统计："
echo "  新增文件: $(git status --short | grep -E '^(A|\?\?)' | wc -l | tr -d ' ')"
echo "  修改文件: $(git status --short | grep -E '^M' | wc -l | tr -d ' ')"

# ── 4. 提交──────────────────────────────────────────────────────────────────
echo ""
echo "🔨 提交中..."
git add -A
git commit -m "$(cat <<'EOF'
feat: 初始化 kimi-fabao 文档结构提取引擎

- 解析层: PDF (PyMuPDF) + DOCX 含修订追踪 (python-docx + lxml)
- 提取层: LLM 滑窗 + 规则预识别混合策略
- 核心模型: Block/Section/Document (Pydantic v2, 不可变)
- Agent 修正: 层级回溯、嵌套自检、上下文重判
- 输出: JSON / Markdown / HTML 审阅报告
- CI/CD: GitHub Actions + Ruff + MyPy + pytest + coverage
- Dev 环境: Dockerfile + DevContainer

Co-Authored-By: Claude Opus 4.6 (1M context) <noreply@anthropic.com>
EOF
)"
echo "✅ 提交完成"

# ── 5. 推送说明────────────────────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  🎉 首次提交完成！"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "📋 接下来，推送到 GitHub："
echo ""
echo "  【方式 A】通过浏览器创建仓库后推送（推荐）："
echo "  1. 打开 https://github.com/new"
echo "     - Owner: 选择你的 GitHub 用户名"
echo "     - Repository name: kimi-fabao"
echo "     - 选择 Private 或 Public"
echo "     - 不要勾选任何初始化选项（README/.gitignore 等）"
echo ""
echo "  2. 然后运行以下命令："
echo ""
echo "     git remote add origin https://github.com/YOUR_USERNAME/kimi-fabao.git"
echo "     git branch -M main"
echo "     git push -u origin main"
echo ""
echo "  【方式 B】使用 gh CLI 创建并推送："
echo "     gh repo create kimi-fabao --public --push"
echo "     或"
echo "     gh repo create kimi-fabao --private --push"
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "🔗 项目链接：https://github.com/YOUR_USERNAME/kimi-fabao"
echo "📖 文档地址：https://github.com/YOUR_USERNAME/kimi-fabao#readme"
echo ""