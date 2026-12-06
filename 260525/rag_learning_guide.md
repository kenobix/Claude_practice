# RAG（Retrieval-Augmented Generation）学習ガイド

WSL2上でプログラムを書きながらRAGを学ぶための学習ロードマップ。
前回Claudeに提示された内容を精査・修正し、学習順序を整理した。

---

Phase 1の実行記録と、Phase 2〜6の[ローカル実装・起動手順・評価結果](README.md)を参照できる。下のSDKやモデルに関する精査結果は、Phase 1を作成した当時の記録。

## 前回の内容の精査結果

### 概念説明（Part 1）: 正確

RAGの定義・必要性・処理フローの説明はすべて正確。

### コンポーネント整理（Part 2）: ほぼ正確

- `text-embedding-004`（Google）は実在するEmbeddingモデルで正しい
- ChromaDB / FAISS / Pinecone はいずれも正しい選択肢
- OpenClawをオーケストレーターとして使う説明も正しい

### コード例（Part 3）: **要注意点あり**

以下の点が現在（2026年時点）は変わっている：

| 箇所 | 前回の内容 | 現在の正しい状況 |
|------|----------|----------------|
| `RetrievalQA` | `langchain.chains` からimport | **LangChain 0.2以降で非推奨（deprecated）**。LCEL（LangChain Expression Language）が推奨される |
| Chroma import | `langchain_community.vectorstores` から | 新しいバージョンでは `langchain_chroma` パッケージに移動 |
| Ollama import | `langchain_community.llms` から | 新しいバージョンでは `langchain_ollama` パッケージに移動 |
| `sentence-transformers` | インストールリストに含まれる | サンプルコード内では未使用。ローカルEmbeddingを使う場合に必要 |
| Geminiモデル名 | `gemini-2.0-flash` | 現在は `gemini-2.5-flash` が推奨 |
| ChromaDB永続化 | `persist_directory` 指定のみ | 新しいChromaDB（0.4+）はデフォルトで自動永続化。`vectordb.persist()` の明示的呼び出し不要 |

### GitHub Pages制約（Part 4）: 正確

静的サイトではサーバーサイド処理が動かないという説明は正確。

---

## RAGの概念整理（修正・補足版）

### RAGとは

RAG（Retrieval-Augmented Generation）とは、AIが回答を生成する前に関連情報を外部から検索・取得して、それをコンテキストとして与える仕組み。

### なぜ必要か

LLM（GPT / Gemini / Claude）には根本的な欠点が2つある：

1. **知識カットオフ** — 学習日時以降の情報を知らない
2. **ドメイン知識の欠如** — 社内ドキュメント・個人メモ・特定の専門資料を知らない

RAGはこれを解決する。

### 処理フロー

```
【事前準備（インデックス作成）】
ドキュメント群（PDF / Markdown / テキスト等）
  ↓ テキスト分割（チャンク化）
  ↓ Embeddingモデルでベクトル化
  ↓ ベクトルDBに保存

【質問時（推論）】
ユーザーの質問
  ↓ 同じEmbeddingモデルでベクトル化
  ↓ ベクトルDBでコサイン類似度検索 → 関連チャンク取得（Retrieval）
  ↓ 「以下の文脈を元に答えて：{取得チャンク}\n質問：{ユーザーの質問}」
  ↓ LLMが回答生成（Generation）
  ↓ 回答
```

### コンポーネントと選択肢

| コンポーネント | 役割 | 選択肢 |
|-------------|------|--------|
| **LLM** | 最終的な文章生成 | Gemini API、Claude API、Ollama（ローカル） |
| **Embeddingモデル** | テキストをベクトルに変換 | `text-embedding-004`（Google）、`nomic-embed-text`（Ollama）|
| **ベクトルDB** | ベクトルを保存・検索 | ChromaDB（ローカル・学習向け）、FAISS（高速・メモリ）、Pinecone（クラウド）|
| **オーケストレーター** | 検索→プロンプト構築→LLM呼び出しの制御 | Pythonコード直書き → LangChain → OpenClaw |

> **重要:** EmbeddingモデルとLLMは別物。LLMをGeminiからOllamaに切り替えても、Embeddingは引き続きGemini APIを使うことができる（品質が高いため推奨）。

---

## 学習ロードマップ

### Phase 1: 基礎理解（1〜2日）

フレームワークを使わずにRAGの動作原理を手で理解する。

**学ぶこと:**
- ベクトル（Embedding）とは何か
- コサイン類似度で「似ている文章」を探す仕組み
- プロンプトエンジニアリングの基礎

**注意: google-generativeai（旧SDK）は2025年に非推奨となった。`google-genai`（新SDK）を使う。**

```bash
pip install google-genai numpy
export GOOGLE_API_KEY="your-api-key"
```

**手を動かす内容:**

実装済みサンプル: [phase1/rag_phase1.py](./phase1/rag_phase1.py)

```python
# Phase1: フレームワークなしの最小RAG（新SDK版）
from google import genai
from google.genai import types
import numpy as np

client = genai.Client(api_key="your-gemini-api-key")

# テキストをベクトル化（ドキュメント用）
def embed_docs(texts):
    result = client.models.embed_content(
        model="gemini-embedding-001",  # text-embedding-004 は旧SDK用
        contents=texts,
        config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT"),
    )
    return np.array([e.values for e in result.embeddings])

# テキストをベクトル化（クエリ用）
def embed_query(text):
    result = client.models.embed_content(
        model="gemini-embedding-001",
        contents=text,
        config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY"),
    )
    return np.array(result.embeddings[0].values)

# コサイン類似度
def cosine_similarity(a, b):
    return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))

docs = ["東京の人口は約1400万人です。", "大阪は西日本最大の都市です。", "富士山の高さは3776メートルです。"]
doc_vecs = embed_docs(docs)

query = "富士山について教えて"
q_vec = embed_query(query)

scores = [cosine_similarity(q_vec, dv) for dv in doc_vecs]
best = docs[np.argmax(scores)]
print("検索結果:", best)

response = client.models.generate_content(
    model="gemini-2.5-flash",
    contents=f"情報: {best}\n質問: {query}"
)
print(response.text)
```

**確認ポイント:**
- ベクトルの次元数を確認する（`gemini-embedding-001` は3072次元）
- 類似度スコアの値の範囲を観察する
- 質問を変えると検索結果がどう変わるか確認する

---

**Phase 1の作業ログ（実行コマンド・テスト結果・用語解説など）は別ファイルにまとめた → [phase1/work_log.md](./phase1/work_log.md)**

---

### Phase 2: ChromaDBとチャンク分割

[文書の読み込みとチャンク分割](rag/documents.py)を確認し、`--size` と `--overlap` を変えて登録する。[ChromaDBの保存処理](rag/search.py)はローカルにデータを保存し、別プロセスから同じ索引を開ける。文書を追加・削除したら、同じディレクトリを再登録して確認する。

### Phase 3: LangChainとLCEL

[LCELパイプライン](rag/api.py)は、検索、文脈の整形、プロンプト作成、模擬回答、出典の返却をつなぐ。検索結果を一度取得し、回答と出典の両方で再利用する。

### Phase 4: PDFと複数ファイル

PDF、Markdown、テキストを同じディレクトリに配置する。検索結果でファイルの相対パスを確かめる。PDFはチャンクがページをまたがず、空白ページがあっても元のページ番号を1始まりで返す。

### Phase 5: 検索の比較と評価

BM25、ベクトル検索、ハイブリッド検索を同じ質問と関連文書の期待値で比較する。固定ベクトルでは検索と順位統合の動きを確認し、ハッシュによるベクトル化では固定長分割と再帰分割を比べる。[評価コマンドと測定結果](README.md#固定入力による評価)を参照する。

### Phase 6: FastAPIとローカルWeb画面

FastAPIは同じアドレスで画面と `POST /ask` を提供する。サーバーはループバックで待ち受ける。[起動手順](README.md#手元で試す)で実行し、検索方式を切り替えて回答の抜粋と出典の対応を確認する。

## 参考資料

- [LangChain 公式ドキュメント（LCEL）](https://python.langchain.com/docs/expression_language/)
- [Google AI Studio（Gemini APIキー取得）](https://aistudio.google.com/)
- [ChromaDB ドキュメント](https://docs.trychroma.com/)
- [Gemini Embedding API](https://ai.google.dev/gemini-api/docs/embeddings)
