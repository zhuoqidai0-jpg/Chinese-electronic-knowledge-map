#!/usr/bin/env bash
# Local-only mode. Deliberately independent of the production API and database.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export ELECTRO_DATA="${1:-$HOME/electrolingua-data}/out"
[[ "$ELECTRO_DATA" == /* && -s "$ELECTRO_DATA/electro.db" ]] || {
  echo "请先执行 bash datasets/restore.sh，或传入已恢复的数据根目录（绝对路径）。" >&2
  exit 1
}
unset DATABASE_URL NEO4J_URI CHAT_MODEL ADMIN_TOKEN UV_PROJECT_ENVIRONMENT
if [[ -z ${BGE_HOME:-} ]]; then
  unset ELECTRO_VECTOR_URI
else
  export ELECTRO_VECTOR_URI="$ELECTRO_DATA/bge.db"
  [[ -s $ELECTRO_VECTOR_URI ]] || { echo '请先构建 BGE 索引。' >&2; exit 1; }
fi
if [[ ! -f frontend/dist/index.html ]]; then
  (cd frontend && npm ci && npm run build)
fi
cd backend
if [[ -n ${BGE_HOME:-} ]]; then
  exec uv run --locked --with onnxruntime --with tokenizers --with milvus-lite uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-18765}"
fi
exec uv run --locked uvicorn app.main:app --host 127.0.0.1 --port "${PORT:-18765}"
