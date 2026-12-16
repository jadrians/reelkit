#!/bin/bash
# Publica ~/reelkit en GitHub como <tu_usuario>/reelkit (privado), en tu cuenta personal.
# Uso: doble clic, o  bash ~/reelkit/publicar_repo.command [usuario/repo]
# Después, para actualizar: cd ~/reelkit && git add -A && git commit -m "..." && git push
set -e
cd "$(dirname "$0")"

if ! command -v gh >/dev/null || ! gh auth status >/dev/null 2>&1; then
  echo "Falta gh autenticado: brew install gh && gh auth login"; exit 1
fi
LOGIN=$(gh api user -q .login)
REPO="${1:-$LOGIN/reelkit}"
echo "== Publicando en https://github.com/$REPO (privado) =="

# Las URLs del README, del plugin y del skill apuntan al repo real
for f in README.md .claude-plugin/plugin.json .claude-plugin/marketplace.json skills/reels-programa-youtube/SKILL.md; do
  sed -i '' -e "s#aprendomx/reelkit#$REPO#g" -e "s#github.com/aprendomx\"#github.com/${REPO%%/*}\"#g" "$f"
done
sed -i '' -e "s#reelkit@aprendomx#reelkit@${REPO%%/*}#g" -e "s#marketplace update aprendomx#marketplace update ${REPO%%/*}#g" README.md
sed -i '' -e "s#\"name\": \"aprendomx\"#\"name\": \"${REPO%%/*}\"#g" .claude-plugin/marketplace.json .claude-plugin/plugin.json

[ -d .git ] || git init -q -b main
git add -A
if git diff --cached --name-only | grep -E '(^|/)(secrets/|token|client_secret).*\.json$|plantillas/microfono\.txt'; then
  echo "Hay archivos privados en el commit; revisa .gitignore"; exit 1
fi
git commit -q -m "reelkit 0.2: listo para equipos (plugin de Claude Code, instalador, sin Velorn)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" || echo "(nada nuevo que commitear)"

gh repo view "$REPO" >/dev/null 2>&1 || gh repo create "$REPO" --private --description "Reels verticales para YouTube Shorts desde programas largos" --source . --remote origin
git remote get-url origin >/dev/null 2>&1 || git remote add origin "https://github.com/$REPO.git"
git push -u origin main
echo
echo "Listo: https://github.com/$REPO"
echo "Para dar acceso de lectura a alguien:"
echo "  gh api -X PUT repos/$REPO/collaborators/<usuario_de_github> -f permission=pull"
