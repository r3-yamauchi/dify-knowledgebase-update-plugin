# knowledgebase_update

**Author:** r3-yamauchi  
**Version:** 0.0.1  
**Type:** tool

## 概要

`knowledgebase_update` は、Dify のワークフローからナレッジベースへテキストまたはファイルでドキュメントを登録・更新するための 2 つのツール（`update` と `upload`）を提供します。Dify API の `create-by-text` / `update-by-text` および `create-by-file` / `update-by-file` エンドポイントを呼び出し、ドキュメント名をキーにした UPSERT（存在すれば更新／なければ新規作成）処理や、分割方法・前処理ルールの厳密な検証を行います。

[![Ask DeepWiki](https://deepwiki.com/badge.svg)](https://deepwiki.com/r3-yamauchi/dify-knowledgebase-update-plugin)

## 主な機能

- **テキスト更新ツール (`update`)**: `create-by-text` / `update-by-text` を自動的に選択し、既存ドキュメントと突き合わせて UPSERT します。
- **ファイルアップロードツール (`upload`)**: Dify の File オブジェクト、base64 文字列、ダウンロード URL など多様な入力形式を受け付け、ファイル API を呼び出します。
- **ドキュメントID 指定更新**: オプションの `document_id` でターゲットを直接指定し、存在確認後に更新します。
- **ドキュメント名による UPSERT**: 実行前に名前で検索し、既存レコードが見つかれば更新・見つからなければ新規作成します。
- **統一されたバリデーション**: `indexing_technique` や `process_rule` の JSON 構造を共通ロジックで検証し、誤設定を早期に報告します。
- **チャンク方式と言語の整合性チェック**: `qa_model` を選択した場合は `doc_language` の指定を必須にし、それ以外では言語ヒントを禁止します。
- **詳細なエラーヒントと操作ログ**: HTTP ステータスごとのガイダンスを付加し、成功時にはツールごとの操作ログを記録します。
- **ドキュメント名の尊重**: `name` を指定した場合は常に保存され、`document_id` が無い場合でも名前（大文字小文字を無視）で既存レコードを検索して更新します。
- **プロバイダー資格情報の一元管理**: `api_uri` / `api_secret` はプロバイダー設定に保存され、各ワークフローでの再入力が不要です。
- **レスポンスの二重出力**: 実行結果は人間可読なテキスト要約と `document_id` を含む JSON の両方で返し、後続ステップで利用しやすくしています。

## 必要条件

- Dify サーバー（SaaS またはセルフホスト）でプラグイン機能が有効になっていること
- ナレッジベース API にアクセス可能な API Secret（プロバイダー設定で管理）
- 対象データセットの ID (`dataset_id`)

## セットアップ手順

1. Dify の管理画面で本プラグインをインストールします。
2. プラグイン（プロバイダー）設定で **API URI**（例: `https://api.dify.ai/v1`）と **API Secret** を入力し、必要に応じて以下を調整します。
   - **タイムアウト（秒）**: HTTP リクエストのタイムアウト。省略時は 30 秒。
   - **再試行回数**: ネットワークエラーや 5xx 応答に対する再試行回数。省略時は 0。
3. ワークフロー（Workflow Studio など）で `update` または `upload` ツールノードを追加し、以下のパラメータを設定します。

## 入力パラメータ

### `update` ツール（テキスト）

| パラメータ | 必須 | デフォルト | 説明 |
| --- | --- | --- | --- |
| `dataset_id` | ✅ | – | アップロード先データセットの ID。 |
| `document_id` | ❌ | – | 既存ドキュメントを直接更新するための ID。存在確認後に更新します。 |
| `name` | ✅ (document_id 未指定時) | – | ドキュメントの登録・更新に利用する名称。`document_id` が無い場合はこの名前（大文字小文字を無視）で既存レコードを検索します。 |
| `text` | ✅ | – | 登録したい本文テキスト。 |
| `indexing_technique` | ✅ | `high_quality` | インデックス品質モード。空文字や未指定の場合も `high_quality` が適用されます。 |
| `doc_form` | ❌ | – | チャンク方式（`text_model` / `hierarchical_model` / `qa_model`）。 |
| `doc_language` | ❌ | – | ドキュメント言語のヒント。`qa_model` 選択時は必須、それ以外では指定できません。 |
| `process_rule` | ✅ | `{"mode": "automatic"}` | JSON 文字列で指定する処理ルール。空文字でも既定値が適用されます。 |
| `timeout_seconds` | ❌ | – | ツール単位のタイムアウト秒数。省略時はプロバイダー設定が適用されます。 |
| `retry_attempts` | ❌ | – | ツール単位の再試行回数。省略時はプロバイダー設定が適用されます。 |

### `upload` ツール（ファイル）

| パラメータ | 必須 | デフォルト | 説明 |
| --- | --- | --- | --- |
| `dataset_id` | ✅ | – | アップロード先データセットの ID。 |
| `document_id` | ❌ | – | 既存ドキュメントを直接更新するための ID。存在確認後に更新します。 |
| `name` | ❌ | – | ドキュメントの登録・更新に利用する名称。`document_id` が無い場合はこの名前（大文字小文字を無視）で既存レコードを検索します。アップロード時のファイル名にも反映され、拡張子が含まれていない場合は元ファイルの拡張子を自動付与します。省略した場合はファイル名を自動使用します。 |
| `file` | ✅ | – | アップロードするファイル。Dify File オブジェクト、base64 文字列、URL、アップロード済みファイル ID などを受け付けます。 |
| `indexing_technique` | ✅ | `high_quality` | インデックス品質モード。 |
| `doc_form` | ❌ | – | チャンク方式（`text_model` / `hierarchical_model` / `qa_model`）。 |
| `doc_language` | ❌ | – | ドキュメント言語のヒント。`qa_model` 選択時は必須、それ以外では指定できません。 |
| `process_rule` | ✅ | `{"mode": "automatic"}` | JSON 文字列で指定する処理ルール。 |
| `timeout_seconds` | ❌ | – | ツール単位のタイムアウト秒数。省略時はプロバイダー設定が適用されます。 |
| `retry_attempts` | ❌ | – | ツール単位の再試行回数。省略時はプロバイダー設定が適用されます。 |

ファイルのメタデータから名前が取得できない状態で `name` を省略するとエラーになります。

`file` と `text` は同時に指定できません。`upload` ツールでは `file` が必須、`update` ツールでは `text` が必須です。

## 処理の流れ

1. プラグインはプロバイダー設定から `api_uri` を、ツールパラメータから `api_secret` を読み込み、どちらかが未設定の場合はエラーを返します。
2. `dataset_id` の指定を検証し、欠けていればエラーを返します。
3. `process_rule` を JSON として解析し、`mode`・`rules`・`pre_processing_rules`・`segmentation` 等の整合性を検証します。
4. `document_id` が指定されていればその ID を使って直接更新し、指定がない場合は `name`（大文字小文字を無視）またはファイル名から候補を決めて UPSERT 方法を切り替えます。`name` に拡張子が含まれない場合は元ファイルの拡張子を付与してアップロードします。
5. 条件に応じてテキスト API もしくはファイル API を呼び出します。
6. API 呼び出し結果を JSON としてワークフローに返却します。通信エラーや Dify API のエラーは、詳細メッセージを含む例外として報告されます。

## Process Rule 設定ガイド

- `mode` は `automatic` / `custom` / `hierarchical` のいずれかです。それ以外は無効として扱われます。
- `custom` または `hierarchical` を選ぶ場合、`rules` オブジェクト内に以下が必要です。
  - `pre_processing_rules`: 各要素に `id`（必須文字列）と `enabled`（必須 bool）を含むリスト。
  - `segmentation`: `separator`（必須文字列）と、`hierarchical` かつ `parent_mode == "full-doc"` の場合を除き `max_tokens`（必須数値）を含む辞書。
- バリデーションに失敗すると、ワークフロー実行時に `Invalid process_rule: ...` 形式のエラーが発生します。

### 設定例

```json
{"mode": "automatic"}
```

```json
{
  "mode": "custom",
  "rules": {
    "pre_processing_rules": [
      {"id": "remove_extra_spaces", "enabled": true},
      {"id": "remove_urls_emails", "enabled": true}
    ],
    "segmentation": {
      "separator": "\n\n",
      "max_tokens": 1000
    }
  }
}
```

## ワークフロー使用例

```yaml
nodes:
  - type: file_input
    name: pdf_input
    config:
      file_type: pdf

  - type: tool
    name: upload_to_kb
    tool: upload
    parameters:
      dataset_id: "550e8400-e29b-41d4-a716-446655440000"
      file: "{{pdf_input}}"
      indexing_technique: "high_quality"
      process_rule: '{"mode": "automatic"}'
```

```yaml
nodes:
  - type: tool
    name: update_summary
    tool: update
    parameters:
      dataset_id: "550e8400-e29b-41d4-a716-446655440000"
      name: "Weekly Report"
      text: "{{workflow.outputs.summary}}"
      indexing_technique: "economy"
      process_rule: '{"mode": "automatic"}'
```

## 制限・注意事項

- アップロード可能な形式は Dify 本体の仕様に準拠します。最新情報は Dify 公式ドキュメントを参照してください。
- 大容量ファイルや API レート制限は Dify 側の設定に依存します。必要に応じて管理者と相談してください。
- ワークフロー中で `file` と `text` を同時に渡した場合や、`process_rule` の形式が不正な場合、本プラグインは例外を送出します。

## トラブルシューティング

- **Missing credentials**: プロバイダー設定の `api_uri` もしくは `api_secret` が未設定です。プラグイン設定を見直してください。
- **Either file or text parameter is required**: `file` と `text` の両方が空です。`upload` では `file`、`update` では `text` を指定してください。
- **ドキュメント名が必要**: `update` ツールでは常に `name` が必須です。テキストにはファイル名がないため、自動補完は行われません。
- **Cannot specify both file and text parameters**: `file` と `text` を同時に指定しています。片方だけ入力してください。
- **Document ID が見つからない**: `document_id` に対応するドキュメントが存在しません。ID が正しいか確認してください。
- **Invalid JSON format for process_rule**: JSON 文字列として解釈できません。エスケープミスや引用符を確認してください。
- **Failed to create/update document: ...**: Dify API からエラーが返っています。レスポンスメッセージを参考に、データセット ID・ファイルサイズ・認証情報などを見直してください。
- **doc_language は qa_model 選択時のみ指定可能**: チャンク方式を `qa_model` に合わせるか、言語ヒントを削除してください。
- **HTTP 401/403/404**: エラーには解決のヒントが付与されます。401/403 は認証情報と権限、404 は `api_uri` や `dataset_id` の入力を再確認してください。
- **Request rejected / フォーマット確認エラー**: アップロードするファイル名に拡張子が含まれているか確認してください。`name` に拡張子が無い場合は元ファイルの拡張子を自動付与しますが、元ファイルに拡張子が無いケースでは手動で指定してください。

## ライセンス

MIT License

## サポート

不具合や改善要望があれば、リポジトリの Issues で報告してください。
