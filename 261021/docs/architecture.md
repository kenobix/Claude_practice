# 構成・データ契約・用語

この文書では予測を受け付ける仕組み、入力データの決まり、専門用語を説明します。
「データ契約」は入力の列や時刻、値の形式をそろえるための決まりです。
構成を知りたい場合は最初の節、分からない語を調べたい場合は末尾の用語集から読めます。

UCI（University of California, Irvine）の公開データ集にある自転車データと、Capital Bikeshareの履歴を別々の予測対象として扱います。
UCIの実験とCapital候補の評価結果を混ぜず、Capital候補の現在の判断は「精度合格・配信不採用」と読み分けてください。
日付付きの調査結果は当時の記録です。現在の結果と文書全体の案内は[プロジェクトREADME](../README.md)にあります。

## 目次

- [アーキテクチャと運用判断](#architecture)
- [データ契約とリーク防止](#data-contract)
- [データプロファイルとtarget分離](#data-profiles)
- [初学者向け用語集](#glossary)

<a id="architecture"></a>

## システムの構成

<a id="architecture--アーキテクチャと運用判断"></a>

### アーキテクチャと運用判断

API（Application Programming Interface）は、プログラムから予測を要求する窓口です。
DB（Database：データベース）は観測値と予測の保存先、CLI（Command Line Interface）はターミナルから操作する入口です。

```mermaid
flowchart TB
    user[予測要求] --> caddy[Caddy：接続先を切替]
    caddy --> blue[Blue：固定したモデル番号]
    caddy --> green[Green：別のモデル番号]
    mlflow[MLflow：モデルと学習記録] --> blue
    mlflow --> green
    blue --> database[PostgreSQL：観測・予測・操作履歴]
    green --> database
```

図はUCI用の標準構成です。BlueとGreenは用途が固定された名前ではなく、切替のたびに配信側と待機側が入れ替わる2つの実行枠です。

<a id="architecture--開発プロファイル"></a>

#### 開発プロファイル

Python 3.12、SQLite、ローカルのMLflowで、データ監査、学習、特徴量の生成、記録の保存を検証できます。
デフォルトのDBと成果物は、Gitへ含めない`data/`以下に保存します。
FastAPIの予測プログラムは`uvicorn`で起動し、HTTP（Hypertext Transfer Protocol）という通信方式で要求を受け付けます。

実行環境を再現する際は`requirements.lock`の固定バージョンを使います。
`pyproject.toml`にはNumPy・pandas・scikit-learnの固定バージョンと、FastAPI・MLflow・psycopgなどの互換範囲を指定しています。
学習の記録には実際にインストールされた全パッケージのバージョンも残します。

学習済みモデルはskopsというライブラリで保存・読み込みします。
使用する予測器はscikit-learnの`HistGradientBoostingRegressor`です。読み込む際は、内部部品`sklearn.ensemble._hist_gradient_boosting.predictor.TreePredictor`を個別に許可します。これを「明示的な信頼型」と呼んでいます。
この許可はプロジェクト内で生成したモデルに限定し、出所不明のモデルには使いません。
配信時はモデルファイル一式（モデル成果物）のSHA-256（Secure Hash Algorithm 256-bit）ハッシュを登録情報と照合してから読み込みます。
ハッシュは内容の一致を調べるもので、作成者の認証を代わりに行うものではありません。

MLflow 3では学習の通常の出力物と、保存したモデルを別の場所で管理します。
登録時は`log_model()`が返す`model_info.model_uri`を使い、`runs:/<run_id>/<name>`という古い保存場所を仮定しません。詳しくは用語集の「モデルとMLflow」にまとめています。

<a id="architecture--composeプロファイル"></a>

#### Composeプロファイル

`compose.yaml`はローカル専用で、PostgreSQLを2つのDB・2つのログインロールに分けます。

- `mlflow` DB / `mlflow_app`ロール: MLflowの実験・モデル登録メタデータ。
- `bikeops` DB / `bike_app`ロール: 観測・予測・配信操作・監視窓。
- Dockerの名前付きボリューム: コンテナを作り直しても残すモデル成果物とPostgreSQLデータ。
- Caddy: 127.0.0.1:8080だけで待ち受ける入口。
- API: 青・緑を別ポートで起動し、モデル版は環境変数で固定。

接続先は自分のPCを指すループバックに限定しています。
外部公開用の認証、TLS（Transport Layer Security）による通信暗号化、常時運用するバックアップサービスは、この学習用構成の範囲外です。
DBとモデル成果物を対応させた別環境への復元試験は実施済みですが、常時稼働サービスの無停止バックアップを保証した結果ではありません。

<a id="architecture--apiと再送"></a>

#### APIと再送

- `/health`はプロセスの生存、`/ready`はモデルとDBの使用可否、`/version`は固定モデル版と成果物ハッシュを返します。
- `/observations`は実績と`available_at`を受け取ります。この実験では利用可能時刻が観測時刻+3時間と一致する場合のみ登録します。
- `/predict`は入力版と時刻を検査し、利用可能な観測から特徴量を作成します。予測行を保存できない場合は成功応答を返しません。
- リクエストIDは一意です。同じID・同じ入力の再送は保存済みの予測・元のモデル版を返し、入力の違うID再利用は409にします。ユニーク制約とトランザクションで並行要求を扱います。Capital stagingでは候補IDも予測行へ保存し、候補を切り替えた後の再送でも元のIDを返します。古い予測行には候補IDが記録されていないため`null`です。

<a id="architecture--手動の青緑切り替え"></a>

#### 手動の青緑切り替え

`deploy promote`は、ほかの配信操作が重ならないようプロセスロックを取得します。
登録モデルと品質条件を確認し、未使用側のAPIを起動して準備状態、モデル番号、成果物の読込を検査します。
決めた入力で予測が成功した場合だけCaddyの設定ファイルを置き換え、設定検査と再読込を行います。
入口の`/version`で切替先を確認した後、配信履歴と実行状態を確定します。途中で失敗した場合は旧接続先へ戻し、失敗した段階を記録します。

DBへの保存とCaddyの切替は、一度にまとめて確定できる処理ではありません。
中断後は`deploy recover`で実際の接続先を調べます。旧バージョンなら再試行できる状態として記録し、新バージョンなら配信履歴を確定します。
未知のバージョンが返った場合は、自動変更せず停止します。旧APIの枠は次の候補を起動するまで残りますが、無停止を保証する構成ではありません。

UCIの通常配信への切替には、登録モデルの`quality_gate=passed`が必要です。
Capitalでは検証・最終評価・運用・判定規則と、人の配信許可も確認します。
Capital候補は運用証拠が不適格だったため配信不採用となり、通常配信は引き続き拒否されます。
以前のモデルへ戻す場合も運用履歴にあるバージョンに限定し、理由と承認者を保存します。学習完了や監視結果だけで自動的に切り替える処理はありません。

<a id="architecture--品質ゲートと監視"></a>

#### 品質ゲートと監視

2026年10月28日の差分監査は、当時のUCI運用と移行候補を記録したものです。
Capital初回候補の評価基準と、その後の判断はCapital文書にまとめています。過去の計画にあるR06〜R09は開発時の作業番号です。

精度の指標にはMAE（Mean Absolute Error：平均絶対誤差）とRMSE（Root Mean Squared Error：二乗平均平方根誤差）を使います。
前者は平均的なずれ、後者は大きなずれの影響も強く受ける値です。どちらも小さいほど誤差が少ないと読みます。

- UCIの初回学習では、検証期間のMAEが前日同時刻ベースラインを厳密に下回ることを品質条件とします。未達版も診断目的で登録されますが、通常の昇格CLIは拒否します。
- `train --evaluate-final-holdout`で初回だけ固定最終ホールドアウトを報告します。既定の`train`とrolling candidateはこの期間を評価しません。固定ホールドアウトはモデル登録・昇格条件に含めません。
- Capitalの`candidate`は凍結protocolと学習締切までに到着したラベルを使い、未登録の候補bundleを作ります。初回bootstrapはincumbentを使わず、validationと独立finalの各期間で候補MAEが履歴baselineより小さく、RMSEがbaseline以下であることを確認します。
- UCIの2012年第3四半期を候補評価、第4四半期を履歴リプレイに使った実行は過去の記録です。これらの期間は新候補の選定に再利用しません。
- API性能は別途運用計測が必要です。この実装の主監視は記録された予測、遅延ラベル、分布です。
- リプレイは7日窓で予測数・ラベル到着率・MAE/RMSEを集計します。24件未満では誤差値を判定に使いません。
- ラグ値のPSI、ラグ欠測率、曜日・時間帯等の入力分布を別々に記録します。PSI 0.2以上と検証時モデルMAEの1.25倍超過は調査用の閾値です。少数ラベルの不確実性や合否を表すものではなく、自動昇格には結び付けません。
- UCIの従来経路は`--diagnostic`による未達版の試験配信を区別します。Capitalの通常配信は全gateと配信許可を要求し、`--diagnostic`では未達条件を上書きできません。

<a id="architecture--capitalの学習参照と監視の版"></a>

#### Capitalの学習参照と監視の版

Capitalでは学習に使った行だけから入力分布の区切りと件数を保存し、比較用の学習参照にします。
分布変化の指標PSI（Population Stability Index）は、この参照と後の入力を比べて計算します。
参照ファイルのハッシュを候補IDへ含め、監視時には元データ、学習行、特徴量、候補報告書との一致を確認します。
実候補を使った監視も実施しましたが、その結果だけで候補全体の配信条件が揃ったとは扱いません。詳しい保存形式は監視の仕様にまとめています。

<a id="data-contract"></a>

## データの決まりと未来情報の混入防止

<a id="data-contract--データ契約とリーク防止"></a>

### データ契約とリーク防止

初学者向けの用語は[用語集](architecture.md#glossary)を参照してください。

この節はUCIモデルのデータの決まりです。予測対象（target）は`hour.csv`の1時間あたりの貸出台数です。
Capitalは別の予測対象として扱います。後の「データ源を分ける設定」で違いを説明しているので、UCIの値や評価期間をそのままCapitalへ流用しないでください。

<a id="data-contract--出典と加工"></a>

#### 出典と加工

- 原本: [UCI Bike Sharing Dataset](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset)、`hour.csv`。
- 出典の利用条件: CC BY 4.0。配布・公開する結果や加工データには出典とライセンスを残す。
- 推奨引用: Fanaee-T, H. (2013). *Bike Sharing* [Dataset]. UCI Machine Learning Repository. [DOI: 10.24432/C5W894](https://doi.org/10.24432/C5W894).
- `mlops-bikectl data download`は公開ZIPを取得し、`hour.csv`だけを抽出する。ZIPとCSVのSHA-256、取得時刻、加工内容を`data/raw/source-manifest.json`に書く。
- `mlops-bikectl data audit`は行数、範囲、時刻の重複・欠け、`cnt`の値域をJSONに記録する。重複時刻・負数・小数・列欠落があればロードを失敗させる。
- 原本をGitへ追加しない。更新版を使う場合は新しい作業DBを作り、別のデータハッシュとして評価する。

<a id="data-contract--時刻とラベル"></a>

#### 時刻とラベル

時刻は`dteday`と`hr`から作ります。タイムゾーン情報がない日時（naive datetime）として扱い、出典に根拠のないUTC（Coordinated Universal Time：協定世界時）への変換や夏時間補正は行いません。
重複する曖昧な時刻も自動修正しません。実験では各行を1時間区間の開始時刻、`cnt`をその区間の確定値と解釈します。

`available_at = timestamp + 3時間`を実験設定にします。これは区間の終了後2時間で値が利用可能になるという想定です。データ自体の実際の配信遅延ではありません。APIは`as_of == target_hour`かつ時間境界に揃った入力のみ受理し、`available_at <= as_of`の行だけを参照します。

<a id="data-contract--入力・特徴量・出力"></a>

#### 入力・特徴量・出力

予測入力の例です。

```json
{
  "request_id": "a-unique-operation-id",
  "target_hour": "2012-07-01T10:00:00",
  "as_of": "2012-07-01T10:00:00",
  "feature_contract_version": "bike-demand-features-v1",
  "data_profile_id": "uci-bike-sharing",
  "target_contract_id": "uci-bike-sharing-cnt-dataset-local-hour"
}
```

UCIではprofile/targetの指定は古いclientとの互換性のため省略できます。新しいclientでは明示を推奨します。Capital APIでは両方が必須で、稼働中APIと一致しない要求を拒否します。

入力に天気、`cnt`、`casual`、`registered`を含めません。対象時刻から暦特徴を計算し、24時間前・168時間前の観測を**時刻キーの完全一致**で参照します。行番号の`shift(24)`は欠けた時間を飛び越えるため使いません。値がない、または利用可能時刻に達していない場合は`NaN`とmissingフラグを作ります。HistGradientBoostingRegressorはこの欠損値を扱い、学習時・配信時とも同じ関数で特徴量を作ります。

応答と予測台帳には、リクエストID、data profile、target contract、対象時間、予測、モデル名・整数版、モデル成果物SHA-256、入力に使った観測のSHA-256、特徴量契約版、特徴量値を記録します。学習runとmodel cardにもdata profile/target contract、データSHA-256、コードrevision、ハイパーパラメーター、環境版、指標、モデル成果物を記録します。DBは初期化時にprofile/targetへ固定し、UCI DBをCapitalとして再利用する要求を拒否します。

<a id="data-contract--時系列分割"></a>

#### 時系列分割

| 用途 | 対象時間 | 方針 |
|---|---|---|
| 学習 | 2011年 | 2012-01-01 03:00までに到着したラベルに限定。設定上の最大到着時刻は2012-01-01 02:00。 |
| 検証 | 2012年1〜3月 | ハイパーパラメーターと初回昇格ゲートをここだけで判断。 |
| 最終ホールドアウト | 2012年4〜6月 | 通常の初回学習時に一度だけ結果を報告。昇格判定に使わない。 |
| リプレイ | 2012年7〜12月 | 固定版APIへ時刻順に要求し、正解到着後の監視を再現。 |

前の時刻の観測値が後続行の特徴量になるのは、当該観測の`available_at`が予測時刻以前である場合に限ります。学習器は2011年データだけでfitします。モデル内蔵のランダム早期終了は使いません。

<a id="data-profiles"></a>

## データ源を分ける設定

<a id="data-profiles--データプロファイルとtarget分離"></a>

### データプロファイルとtarget分離

`DATA_PROFILE_ID`は、入力データ、予測対象、モデル名、保存先、運用設定を一組として選びます。プロファイル定義は[`configs/data-profiles/`](../configs/data-profiles/)にあり、APIの`/version`と`/ready`、学習report/model card、予測台帳にもIDとtarget contract IDを残します。

<a id="data-profiles--uci-bike-sharing（現行）"></a>

#### UCI Bike Sharing（現行）

- profile: `uci-bike-sharing`
- target contract: `uci-bike-sharing-cnt-dataset-local-hour`
- 予測対象: UCI `hour.csv`の`cnt`。casualとregisteredのレンタルを合計した時間単位の値。
- 時刻: データセット内のnaive時刻。根拠のないUTC変換はしない。
- `timestamp + 3時間`でラベルが利用可能になる設定は、過去データを再生するための仮定。実際のfeed遅延を表さない。
- 従来のモデル名、DB、ポート、Compose起動方法を維持する。古いUCI要求ではprofile/target項目を省略できる。

<a id="data-profiles--capital-bikeshare（隔離された移行実験）"></a>

#### Capital Bikeshare（隔離された移行実験）

- profile: `capital-bikeshare`（`migration-only`）
- target contract: `capital-trip-starts-hourly-v1`
- 予測対象: trip履歴の`started_at`を時間単位に数えたtrip starts。UCI `cnt`と同じ計測対象とはみなさない。公式月次履歴の除外・集計母集団にも依存する。
- 時刻: `America/New_York`のローカル壁時計として解釈する。元の時刻文字列にoffsetがないため、UTC時刻は復元できない。
- 春の存在しない時間は作らない。秋に2回現れる曖昧な時間は、元データから区別できないため時間全体を集計から除外する。APIもその壁時計時刻を受け付けない。
- monthly archiveの公開タイミングと、実験上の`timestamp + 3時間`は別の概念。3時間は実測された公開SLAではない。
- 過去の再集計CSV・manifest schema 2は`data/derived/capitalbikeshare-next/`に保存してある。元の41 ZIPを検査した成果で、期間は2023-01〜2026-04。R04対応後は同じ41 ZIPを`data/derived/capitalbikeshare-r04-tzdata2026-5/`へschema 3で再集計し、timezone供給元を記録した。schema 3のCSV hashがschema 2と一致しても、原本と期間は同じなので新しい評価データではない。どちらも新規評価に再利用しない。
- timezoneは依存lockで`tzdata==2026.5`に固定し、OSのtimezone databaseを参照せず、Python package内の`America/New_York` TZifファイルを集計・manifest検査・APIで直接使う。manifest schema 3とtraining reportにprovider、package版、zone名、バイト数、zone-file SHA-256を記録する。schema 2は既存データの監査・seed用に後方互換で読めるが、新しい評価protocol/candidateにはschema 3を要求する。
- Capital用SQLiteへ29,177時間をseedし、profile/target metadataと単一のdata hashを確認した。これはDB分離・hash保存の証拠で、隔離PostgreSQL/MLflow/Composeの起動やmodel loadingの証拠ではない。
- その後、2026年10月分を含む47原本を取得し、新しい入力と評価条件を固定しました。2026年6〜7月の検証、8〜9月の最終評価は実施済みで、同じ期間を次の候補選びに再利用しません。
- 学習参照と候補は作成済みですが、配信承認はありません。APIを本番利用可能と表示したり、UCIモデルのバージョン3をCapitalの現行モデルとして比較したりしません。

<a id="data-profiles--apiの要求識別"></a>

#### APIの要求識別

Capitalの`POST /observations`と`POST /predict`には、両方を明示します。

```json
{
  "data_profile_id": "capital-bikeshare",
  "target_contract_id": "capital-trip-starts-hourly-v1"
}
```

片方の欠落、別profile、別target contractはHTTP 409で拒否します。UCIでは古いclientとの互換性のため、両方を省略できます。DBも初回初期化時にprofile/targetへ固定され、別profileからの再利用を拒否します。Capitalには別DB URL・別Compose projectを使います。

<a id="data-profiles--capital用の隔離compose設定"></a>

#### Capital用の隔離Compose設定

次の設定確認はDocker Desktopが起動し、リポジトリrootに`.env`がある場合に実行できます。

```bash
cd ~/work/claude_practice/261021
docker compose -f compose.yaml -f compose.capital.yaml config -q
```

Capitalの標準Compose構成は`bike-mlops-capital`というプロジェクト名を使い、DBとモデル成果物の保存領域もUCIから分けます。
ホスト側で使うポートは次のとおりです。UCIの設定を置き換えません。

| 接続先 | UCI | Capitalの標準設定 |
|---|---:|---:|
| PostgreSQL | 55432 | 55433 |
| MLflow | 5000 | 5001 |
| Blue / Green | 8001 / 8002 | 8101 / 8102 |
| 予測の入口 | 8080 | 8180 |

Capital標準設定でのMLflow画面は`http://127.0.0.1:5001`、予測の入口は`http://127.0.0.1:8180`です。

Capital用ホストCLIは、profileとMLflow URLを同時に指定します。

```bash
DATA_PROFILE_ID=capital-bikeshare \
MLFLOW_TRACKING_URI=http://127.0.0.1:5001 \
  ./.venv/bin/mlops-bikectl data audit
```

`./scripts/bikectl`を使う場合も、先頭に`DATA_PROFILE_ID=capital-bikeshare`を付けるとCapital用のPostgreSQL `55433`とMLflow `5001`を選びます。UCI profileでは従来どおり`.env`の`APP_DB_HOST_PORT`（既定`55432`）とMLflow `5000`です。コマンド行で明示した`DATABASE_URL`と`MLFLOW_TRACKING_URI`は`.env`より優先されます。

上のポートは`compose.capital.yaml`の標準設定です。2026年11月14日以降の実候補試験では、さらに専用の環境とポートを使いました。
候補の登録、APIの準備完了、監視、復元は隔離環境で確認済みです。ただし運用試験は記録時刻の逆行で受け入れられず、候補は配信不採用となりました。
APIの`ready`が成功することと、配信が承認されていることは別です。保存先とポートを確認せず、過去の例を既存環境へ実行しないでください。

<a id="data-profiles--特徴量の情報時点"></a>

#### 特徴量の情報時点

現在の共通feature contractは予測対象時刻から計算できる暦情報と、同じtarget profileの24時間前/168時間前の確定countだけを参照します。未来に休日featureを追加するなら、対象時点で既知の暦だけを使います。天候を追加するなら予報発表時刻を保持した予報値に限定し、後から確定した対象時刻の実測天気を入力しません。

<a id="glossary"></a>

## 用語集

<a id="glossary--初学者向け用語集"></a>

### 初学者向け用語集

このプロジェクトのREADME、設計書、データ説明、運用手順、作業記録に出てくる主な専門用語をまとめています。複数のプロジェクトで使う用語の定義は[共通用語集](../../docs/engineering/glossary.md)を参照してください。

<a id="glossary--データと予測"></a>

#### データと予測

| 用語 | かんたんな説明 |
|---|---|
| データセット | 分析や学習に使うデータの集まりです。UCIでは時間別貸出台数、Capitalでは利用履歴から集計した時間別利用開始件数を扱います。 |
| CSV / JSON | CSV（Comma-Separated Values）はカンマで列を区切る表形式のテキスト、JSON（JavaScript Object Notation）は項目名と値を組にしたテキストです。データや処理結果の保存に使います。 |
| YAML / TOML | 設定を人が読み書きしやすく保存する形式です。YAML（YAML Ain't Markup Language）はCompose設定、TOML（Tom's Obvious Minimal Language）はPythonパッケージ設定に使います。 |
| CC BY 4.0 | 出典を表示すれば再配布や改変ができるCreative Commonsライセンスです。元データの利用条件を守ってください。 |
| データ監査 | データの件数、値、時刻の重複や欠けなどを調べ、問題がないか記録することです。 |
| [データ契約](../../docs/engineering/glossary.md#software) | この基盤で共用する入力列、値の形式、時刻の扱いを定めます。 |
| source manifest | データの取得元、取得時刻、元ファイルとCSVのハッシュなどを書いた出所記録です。 |
| [ハッシュ / SHA-256](../../docs/engineering/glossary.md#network) | 元データ、CSV、モデル成果物などが、目録や登録情報に記録した内容と一致するかを確かめます。 |
| naive datetime | タイムゾーン情報が付いていない日時です。このデータでは、出典に根拠がないためUTCなどへ勝手に変換しません。 |
| UTC / 夏時間 | UTC（Coordinated Universal Time）は協定世界時です。夏時間（Daylight Saving Time、DST）は、地域によって季節に合わせて時計を進める制度です。出典に根拠のない変換や補正は行いません。 |
| [特徴量 (feature)](../../docs/engineering/glossary.md#ml) | このモデルでは時刻、曜日、24時間前の貸出台数などを使います。 |
| feature contract version | 学習と予測で共有する特徴量の並び・意味を識別するバージョンです。違う条件の入力を誤って使わないために指定します。 |
| [ラベル / 目的値](../../docs/engineering/glossary.md#ml) | UCIでは貸出台数 `cnt`、Capitalでは1時間あたりの利用開始件数です。 |
| `available_at` | 実績値が使えるようになった時刻です。観測時刻とは別に管理します。 |
| `as_of` | 予測を出す時点です。この時点ですでに使える情報だけを予測材料にします。 |
| ラグ (lag) | 過去の値を予測材料に使うことです。例: 24時間前や168時間前の貸出台数。 |
| 欠損 / NaN | 欠損は値が記録されていない状態です。NaN（Not a Number）は数値として扱えない値の表現で、この実装では数値の欠損にも使います。 |
| [特徴量リーク](../../docs/engineering/glossary.md#ml) | この基盤では、予測時点 `as_of` より後で使えるようになった実績を特徴量に入れるとリークになります。 |
| 時系列分割 | 時刻の順を保ってデータを学習用・検証用・最終確認用に分ける方法です。未来の行を過去の学習へ混ぜません。 |
| 学習 / 検証 / holdout | 学習はモデルを作るデータ、検証は設定や合否を決めるデータ、holdoutは最後に一度だけ性能を見るために取り置くデータです。 |
| replay (リプレイ) | 過去の時刻順にAPIへ予測を送り、当時の運用を再現することです。 |
| baseline (基準値) | 比較相手になる簡単な予測方法です。このプロジェクトでは前日の同じ時刻の値を使い、それがない場合は学習データの曜日・時刻別平均、さらに全体平均を使います。 |
| 指標 (metric) | 性能や状態を数値で表したものです。MAEやRMSEが予測誤差の指標です。 |
| MAE | Mean Absolute Error、平均絶対誤差です。予測と正解の差を絶対値にして平均します。貸出台数なら平均で何台ずれたかを表し、小さいほど良い値です。 |
| RMSE | Root Mean Squared Error、二乗平均平方根誤差です。差を二乗して平均し、その平方根を取ります。大きく外した予測の影響を強く受け、小さいほど良い値です。 |
| percentile / パーセンタイル | 数値を小さい順に並べたとき、指定割合までの値です。例: p95は応答時間の遅い側5%を除いた境目を示します。 |
| [p95 latency](../../docs/engineering/glossary.md#verification) | この基盤の運用ベンチマークでは、記録した応答時間からnearest-rank法でp95を求めます。p95が250msなら、測定した応答の少なくとも95%は250ms以内です。 |
| nearest-rank法 | パーセンタイルの位置を`ceil(割合 × 件数)`番目として選ぶ計算方法です。計算手順による差を避けるため、報告ではこの方法を固定します。 |
| 運用benchmark | 決めた入力をAPIへ送り、応答時間・失敗数・予測形式などを測る試験です。精度を測る試験ではありません。 |
| PSI | Population Stability Indexです。入力データの分布が学習時などの参照分布からどれだけ変わったかを調べます。変化を調査するきっかけに使い、自動でモデルを切り替える判定にはしません。 |
| 品質ゲートの条件と判定 | `quality_gate`は合否のルール、`quality_gate_passed`は今回の結果です。初回CapitalモデルはMAEがbaselineより厳密に小さく、RMSEもbaseline以下である必要があります。validation、final精度、運用のgateは別々に記録します。 |
| 検証 (validation) | 学習したモデルを別の期間の正解と比べ、設定や配信可否を決める評価です。最終holdoutとは役割が違います。 |

<a id="glossary--モデルとmlflow"></a>

#### モデルとMLflow

| 用語 | かんたんな説明 |
|---|---|
| 機械学習 | 例から規則を学び、新しい入力への予測を作る方法です。 |
| 回帰 (regression) | 数量や金額など、数値を予測する機械学習の種類です。このモデルは貸出台数を予測します。 |
| モデル | 学習した規則を使って新しい入力から予測値を計算するものです。このプロジェクトでは、時刻や過去の利用実績から、1時間の利用件数を予測します。 |
| HistGradientBoostingRegressor | scikit-learnにある回帰モデルです。複数の決定木を順に組み合わせて、数値を予測します。 |
| scikit-learn | Pythonで機械学習を行うためのライブラリです。 |
| MLflow | 学習の記録、モデルファイルの保存、モデル版の管理をするソフトウェアです。 |
| experiment / run | experimentは関連する試行のまとまり、runはその中の一回の学習や評価の記録です。 |
| candidate / incumbent | candidateは新しい比較候補、incumbentは候補と比べる現在の基準モデルです。 |
| training cutoff | 学習に使ってよいデータの時刻上の境界です。この実験ではその時点までに利用可能なラベルだけを使います。 |
| rolling evaluation | 時刻の境界を決め、過去で学習して後の期間で評価する方法です。期間ごとに同じ手順を繰り返せます。 |
| model registry (モデル登録簿) | 名前と版番号を付けて、学習済みモデルを管理する場所です。 |
| モデル版 | 登録されたモデルの番号です。版1と版2は別々の保存・配信対象です。 |
| model URI | URI（Uniform Resource Identifier）は資源を識別する文字列です。モデルの場合は`models:/bike-demand/2`などと書きます。 |
| model artifact | 学習済みモデルを読み込むためのファイル一式です。プログラム本体のほか、読み方を示す`MLmodel`などを含みます。 |
| `MLmodel`ファイル | artifactの中身や読み込み方法をMLflowに伝える説明ファイルです。これがない場所は、読み込めるMLflowモデルとして認識できません。 |
| artifact store | MLflowがモデルや学習時のファイルを保存する場所です。画面やDBに記録されたURIから実ファイルを取得します。 |
| MLflow 3のlogged model | MLflow 3がモデルをrunの通常ファイルとは別に管理する仕組みです。`log_model()`が返すURIやmodel IDを登録・読み込みに使います。 |
| model card | モデルの目的、使ってよい範囲、データ、注意点をまとめた説明書です。 |
| ハイパーパラメーター | 学習前に人が決めるモデルの設定値です。例: 木の数や学習率。 |
| [品質ゲート](../../docs/engineering/glossary.md#operations) | UCIでは検証MAEの改善を確認し、Capitalでは検証・最終評価のMAEとRMSEを確認します。配信には精度以外の運用条件や承認も必要です。 |
| `READY`状態 | MLflowがモデル版の登録処理を終え、保存先を参照できる状態です。品質ゲート合格を意味する`passed`とは別の状態です。 |
| skops | scikit-learnモデルを保存・読み込みするためのPythonライブラリです。読み込み時に、含まれる型を確認できます。 |
| 明示的な信頼型 | skopsに「この種類のPython部品は読み込みを許可する」と個別に指定した型です。このプロジェクトでは`TreePredictor`だけを許可し、何でも許可する設定より範囲を限定しています。 |

MLflow 3ではモデルの保存場所が従来と変わりました。このプロジェクトで起きた`No such artifact: 'MLmodel'`は、モデルをrun内の古いパスから登録し、実際のモデル保存場所を指していなかったことが原因です。修正版は`log_model()`が返すモデルURIとIDを登録に使います。[MLflow 3移行ガイド](https://mlflow.org/docs/latest/ml/mlflow-3)も、返されたモデルURIを使う方法を案内しています。

<a id="glossary--apiと実行環境"></a>

#### APIと実行環境

| 用語 | かんたんな説明 |
|---|---|
| [MLOps](../../docs/engineering/glossary.md#operations) | この基盤では需要予測の学習記録、モデル版の管理、配信可否の判断、配信後の観測を扱います。 |
| [API](../../docs/engineering/glossary.md#software) | この基盤では `/predict` で予測要求を受け付けます。 |
| FastAPI | このプロジェクトのAPIをPythonで作るために使うライブラリです。 |
| Uvicorn | FastAPIのプログラムをネットワークから呼び出せるように動かすサーバーです。 |
| CLI | Command Line Interfaceです。ターミナルで文字のコマンドを入力して操作する窓口です。 |
| endpoint (エンドポイント) | APIの機能ごとのURLです。例:`/ready`は使用準備ができたかを返します。 |
| PostgreSQL | 複数の利用者やサービスで使うデータを保存するデータベースソフトウェアです。 |
| SQLite | 1つのファイルで扱える小型データベースです。ローカルの試行に使います。 |
| psycopg | PythonプログラムからPostgreSQLへ接続するためのライブラリです。 |
| DB / SQL | DB（Database）はデータベースです。SQL（Structured Query Language）は、保存した行を検索・追加・更新するための言語です。 |
| Caddy | APIの前に立ち、入口URLの要求をBlueまたはGreenへ渡すWebサーバーです。 |
| staging (隔離試験環境) | まだ正式配信を許可していないcandidateを、利用者向けruntimeから分けて試す環境です。試験結果だけで正式配信になるわけではありません。 |
| fail-closed | 必要な確認情報が欠けた場合に通してしまわず、処理を拒否する作り方です。 |
| deployment permission | モデルを配信してよいかの最終状態です。精度・運用gateと、理由付きの人の承認が揃うまではblockedにします。 |
| Docker image / container | imageは実行に必要なソフトをまとめた雛形、containerはその雛形から起動した実物です。 |
| image build | Dockerfileと必要なファイルからDocker imageを作る処理です。依存ライブラリの取得などで時間がかかることがあります。 |
| Docker Engine / daemon | コンテナを実際に作成・起動するDockerの実行部分です。Docker CLIはこれに命令を送ります。 |
| Docker Compose | 複数のcontainerやネットワーク、保存領域をまとめて起動・停止する仕組みです。 |
| named volume | Dockerが管理する保存場所です。containerを作り直してもDBやartifactを残せます。 |
| port (ポート) | ネットワーク上で、どのプログラムに接続するかを分ける番号です。8001と8002はAPIの別枠に割り当てています。 |
| HTTP 503 | 接続先が要求を処理できないと返した状態です。このプロジェクトでは、モデルの読み込み失敗や、予測を監査記録へ保存できない場合などに返します。 |
| tracking URI | 学習記録やモデル登録情報を管理するMLflowサーバーの接続先です。 |
| loopback | 自分のPC自身を指す接続先です。`127.0.0.1`に公開したサービスは、通常ほかのPCから直接アクセスできません。 |
| TLS | Transport Layer Securityです。通信を暗号化し、接続先を証明書で確認する仕組みです。 |
| WSL 2 | Windows Subsystem for Linuxのバージョン2です。Windows上でLinuxを動かす仕組みで、この作業ではUbuntuとDocker Desktopをつなぎます。 |
| venv | Pythonのライブラリをプロジェクトごとに分けて入れる仮想環境です。 |
| 依存ライブラリ / 版固定 | 依存ライブラリはプログラムが使う別ソフトです。版固定は使う版を指定し、環境差による動作変化を抑えます。 |
| psycopg接続とデータベースロール | ロールはデータベースへ入るための利用者名と権限です。用途ごとに分けて権限を限定します。 |

<a id="glossary--配信と運用"></a>

#### 配信と運用

| 用語 | かんたんな説明 |
|---|---|
| health / readiness | healthはプログラムが動いているか、readinessはモデルやDBが使えて予測を受けられるかを表します。containerがUpでもreadinessが失敗することがあります。 |
| Blue / Green | 同じ役割を持つAPI枠を2つ用意する方式です。片方で新版を試し、準備ができてから入口を切り替えます。 |
| reverse proxy / Caddyfile | リバースプロキシは、受け取った要求を別のAPIへ転送するサーバーです。CaddyfileにはCaddyの転送先などの設定を書きます。 |
| active slot | Caddyが現在要求を渡しているAPI枠です。 |
| promote (昇格) | 確認済みのモデルを配信対象に切り替える操作です。このプロジェクトでは理由と承認者を記録します。 |
| rollback (差し戻し) | 問題が起きたとき、以前のモデル版へ戻す操作です。 |
| deployment state / 台帳 | どのモデル版をどの枠で配信しているか、いつ誰が変えたかの記録です。 |
| deployment lock / process lock | 同時に昇格コマンドが複数走って状態を壊さないよう、一度に1つの処理だけにする仕組みです。 |
| deploy recover | 昇格が途中で中断した後に、Caddyの実際の転送先と台帳を照合して整えるコマンドです。 |
| prediction parity check / probe | 同じ入力を保存済みモデルとAPIに渡し、予測とモデル版・ハッシュが一致するか確認する試験です。 |
| runbook | 起動、更新、障害対応などの操作手順書です。 |
| request ID | 1回の予測要求につける識別番号です。同じ要求を再送したとき、二重に処理しないために使います。 |
| idempotency (冪等性) | 同じ操作を何度繰り返しても、結果が重複して増えない性質です。 |
| transaction (トランザクション) | データベースの複数の更新をひとまとまりとして扱う仕組みです。途中だけ反映されるのを防ぎます。 |
| unique constraint (一意制約) | 同じIDなどの重複登録をデータベースが拒否するルールです。 |
| CPU | プログラムの計算を実行する装置です。このプロジェクトのモデル学習はCPUで行います。 |
| API latency / throughput | latencyは1要求の応答にかかる時間、throughputは一定時間に処理できる要求数です。MAE/RMSEの予測誤差とは別の性能です。 |
| source revision / working tree | 前者は実行コードのGit上のバージョン、後者は作業中のファイル群です。`dirty`は未コミットの変更がある状態を表します。 |
| source tree hash | 実行コード一式から計算した指紋です。報告に記録し、実際に使ったコードをあとで識別する手掛かりにします。 |
| seed (初期投入) | この文書ではDBに過去の観測データをあらかじめ登録することです。乱数を固定するseedとは別の用法です。 |
| Host allowlist | サーバーが受け入れる接続先名を限定する設定です。Docker内部の`mlflow:5000`とローカルUI用の名前を許可しています。 |
| DNS rebinding対策 | 怪しいWebページがブラウザー経由でPC内部のサービスへ接続する攻撃を防ぐ仕組みの一つです。MLflowはHost名を確認します。 |
| DNS | Domain Name Systemです。サーバー名から接続先のアドレスを調べる仕組みです。 |

<a id="glossary--監査と残作業計画"></a>

#### 監査と残作業計画

| 用語 | このプロジェクトでの意味 |
|---|---|
| artifactの固定 | 学習が終わったモデルファイルを保存し、そのハッシュを記録することです。後の評価でその同じファイルを使うために行います。同じ設定でもう一度学習するだけでは、同じファイルを使った証拠にはなりません。 |
| 評価protocol（評価手順の約束） | 学習・検証・最終評価の期間、使うデータ、比較相手、合否基準を評価前に決めた記録です。結果を見てから都合のよい期間や基準に変えることを防ぎます。 |
| 評価期間の消費台帳 | どの期間をどの候補の評価に使ったかを残す記録です。一度結果を見た期間を、新しい候補の未使用の最終評価として扱わないために使います。 |
| out-of-time評価 | 学習・候補選定より後の期間で予測を確かめることです。モデルを作る時期から時間が進んでも予測が役立つか調べます。 |
| blind holdout | 候補を決める人が結果や正解を見ていない、最後の評価用データです。今回の新データは全期間の集計値を監査で見ているため、この呼び方は使いません。 |
| target契約 / データプロファイル | 何を何件と数えるか、時刻や欠損をどう扱うか、どのデータを使うかという設定です。UCIの貸出台数と新データの乗車開始件数を取り違えないために分けます。 |
| snapshot / lockファイル | snapshotはその時点のコードやデータの保存物、lockファイルは実際に使うライブラリの版を揃える記録です。過去と同じ環境を作る手掛かりになります。 |
| DBのロック | DBの検査中などに、別の処理による書き換えを待たせる仕組みです。検査を終えてロックを解放すると再び変更できます。ライブラリの版を記録するlockファイルとは用途が違います。 |
| measurement_status / not_evaluated | measurement_statusは要求数・エラー・応答時間などの数値条件の結果です。数値が良くても、入力の出典や監査の検証が未完了なら運用gateをnot_evaluated（未評価）に保ちます。 |
| operational plan（運用測定計画） | APIの測定前に、使うモデル・データ・対象時間・要求数・合否条件を保存する記録です。記録しただけでは性能が測れたことや配信の承認を意味しません。 |
| fixture / 回帰試験 | fixtureは試験用に作った小さな決まったデータです。回帰試験は、修正によって以前できていた処理が壊れていないかを確かめる試験です。 |
| evidence bundle（配信証拠の束） | 候補の精度・運用・監視・復旧の報告書本体と、それぞれの指紋を1つにまとめたファイルです。承認した報告書と読み込み時の報告書が同じか検査します。[仕様と限界](capital.md#capital-deployment-evidence)を参照してください。 |
| content-addressed path | ファイル内容の指紋を保存場所の名前に使う方法です。内容が変わると名前も変わります。ただし、書き換え権限を持つ人を認証する仕組みではありません。 |
| attestation（観測の申告） | 試験を行った側が「この結果を観測した」と記録することです。ここでは報告書同士の一致を検査しますが、署名や本人確認を提供せず、報告書を読むだけで試験を自動再実行するわけでもありません。 |
| bins / quantile（区切り / 分位点） | 数値をいくつかの区間に分ける境界です。分位点は値を小さい順に並べて同じ割合ごとに区切る目安です。この基盤では学習時の境界を保存して、後の分布と同じ物差しで比べます。 |
| training reference（学習参照） | モデルが勉強したときの入力分布を記録した比較用の資料です。使った行・期間・欠測・区切りをモデルへ結び付け、別データと取り違えないようにします。[仕様](monitoring.md#training-monitor-reference)を参照してください。 |
| request journal / JSONL | 要求ごとの予定・送信直前・応答確認を追記する記録です。JSONL（JSON Lines）は1行に1つのJSONを書く形式です。強制終了した場合にも途中経過を調べるために使います。 |
| fsync | メモリ上の書込データをディスクへ保存するようOSへ求め、完了を待つ操作です。この基盤は送信直前と結果の記録で使います。装置の故障まで防ぐ保証ではありません。 |
| SIGTERM / SIGKILL | 実行中のプログラムを止めるLinuxの通知です。TERMは終了処理の機会があります。KILLは即座に止めるため、終了処理や失敗reportが残らない場合があります。 |
| 遅延commit / 結果未確定 | APIを呼んだ側が待ち切れなくなった後に、サーバーのDB保存だけが完了する場合があります。「応答がない」「まだDBで見えない」だけでは未処理と決めず、同じ要求IDを調べます。 |
| heartbeat / 処理中の定期表示 | 長い処理の途中で「いま何を待っているか」を一定間隔で表示することです。表示が続いていても、処理の成功やサーバーの正常稼働を保証するものではありません。 |
| quiescent snapshot / 書込みを止めた対応保存 | APIやモデル管理サービスの書込みを止めてから、DBとモデルfileを組として保存します。動き続けるシステム全般を無停止でbackupできるという意味ではありません。 |
| sequence / DBの連番 | DBが次の行番号などを作るために持つカウンターです。復元時は行数だけでなくカウンターの現在値も照合し、次の書込みで番号が衝突する問題を見逃さないようにします。 |
| torn tail / SHA鎖 | torn tailは中断で最後の行が途中になった状態です。SHA鎖は各行へ前の行の指紋を持たせ、順序や内容の破損を調べる方法です。本人確認や電子署名にはなりません。 |
| consumer / producer | consumerは保存された証拠を読み、使えるか検査する処理です。producerは試験を実行し、結果の記録を作る処理です。両者の結果が一致していても、合成試験を実候補の証拠に置き換えることはできません。 |
| head / live head | headは追記履歴の最新記録を指すハッシュです。live headの照合では、実際の管理先で現在の値を読み、手元に保存した値と比べます。コピー環境の値では元の管理先の最新性を確認できません。 |
| fence / publishing | review公開の途中で、別の書き込みが割り込まないようにする保護状態です。保護用ファイルだけが残った場合は、内容を保全し、診断後に明示的な回復操作を行います。 |
| 事後review / disposition | 事後reviewは、処理完了後に証拠が不適格と分かった場合の審査です。dispositionは候補を保留・不採用にする判断記録です。元の試行を書き換えたり、登録先の配信許可を変更したりする処理とは分けています。 |
| complete marker | 複数ファイルの保存が完了したことを示す印です。印だけで成功とせず、報告書、行別結果、DBとの一致も確認します。 |
| metadata | データ本体を説明する付随情報です。モデル番号、候補ID、操作ID、承認理由などを対応付け、違う試験の結果を取り違えないようにします。 |
| [CI / artifact](../../docs/engineering/glossary.md#operations) | この基盤では試験ログ・保存結果をCIの成果物として照合し、学習済みモデルはモデル成果物として別に管理します。 |
| UUID | Universally Unique Identifierです。別の操作と識別子が重複しにくいように作る値で、この基盤では試行の識別などに使います。 |

<a id="glossary--時計調査とci証拠の用語"></a>

#### 時計調査とCI証拠の用語

[時計の追加調査](clock-history.md#clock-followup)と[CI保守](runbook.md#ci-artifact-maintenance)で使う言葉です。

| 用語 | このプロジェクトでの意味 |
|---|---|
| UTC / CLOCK_REALTIME | UTCは世界共通の時刻の基準です。CLOCK_REALTIMEはOSが返す現在日時で、同期によって前後へ動くことがあります。UTC形式で表示しただけでは、そのPCの時計が正確だと証明できません。 |
| MONOTONIC / MONOTONIC_RAW | 経過時間を調べるLinuxの時計です。MONOTONICは現在日時の急な変更で直接巻き戻る時計ではありませんが、周波数補正の影響を受けます。RAWはその補正を受けない比較用の時計です。どちらも外部の正しい1秒と常に一致する保証ではありません。 |
| QPC / bracket採取 | QPC（QueryPerformanceCounter）はWindowsの経過時間カウンターです。bracket採取はWindowsの読取をWSL側の前後2回の読取で挟み、通信待ちの幅も含めて比較する方法です。同時に読んだことにはしません。 |
| NTP / offset / step / slew | NTP（Network Time Protocol）はネットワーク越しに時計を合わせる通信規約です。offsetは時計の差、stepは日時を一度に動かす補正、slewは進む速さを少しずつ変える補正です。通信で見積もった差にも誤差があります。 |
| chronyd / chronyc | chronydは時計を合わせる常駐プログラム、chronycはその状態を問い合わせる道具です。設定を変える機能もあるため、今回使うのは明示した読取コマンドだけです。 |
| systemd-timesyncd / W32Time | 前者はUbuntu側、後者はWindows側の時計同期サービスです。この環境でどちらが動いているかを確認しています。サービスが動作中というだけでは時計の正確さは証明できません。 |
| PHC / Hyper-Vのptp0 | PHC（PTP Hardware Clock）は時計を参照する装置の一種です。PTPはPrecision Time Protocolの略です。今回のWSLでは仮想化基盤側の時計を`/dev/ptp0`で参照しています。装置の存在だけでは、使用中のプロセスや元の時計の正確さは分かりません。 |
| tick / freq / ppm | tickとfreqはLinuxの時計の進み方を補正する値です。ppmは100万分のいくつかを表す割合で、1,000ppmは0.1%です。tick=11000を11,000Hzという意味にはせず、freqとの組合せで解釈します。 |
| PID / namespace / comm | PID（Process Identifier）は実行中のプログラムの識別番号、namespaceはOS内で見える範囲を分ける仕組みです。同じプロセスでも見えるPIDが異なります。commは短い表示名で、同名というだけでは実行ファイルや管理元を特定できません。 |
| exe / 開始tick / 親process | exeは実際の実行file、開始tickはそのprocessが起動した時点を表す値です。PIDの再利用を見分けるため併用します。親processは現在の親で、元の起動者が終了して親が変わる場合もあります。 |
| fd / socket inode | fdはprocessが開いているfileや通信口の番号です。socket inodeはOS上の通信口を照合する手掛かりです。今回、processのfdとそのprocessのUDP一覧を合わせ、応答した名前だけで所有者を決めないようにしています。 |
| setter / syscall / kernel trace | setterは時計の変更を要求した側を指す調査用の呼び方です。syscallはプログラムからOSへの要求、kernel traceはOS内部の出来事の記録です。変更要求だけでなく戻り値と時計の変化を対応付けます。 |
| ELF / Build ID / symbol | ELFはLinux実行fileの形式、Build IDはbuildを識別する手掛かり、symbolは関数や変数の位置などの情報です。関数の位置が分かっても、実行中の変数の値まで読めたことにはなりません。 |
| future拒否 / 時計資格 | future拒否は、証拠の時刻が検証時点より未来なら受け入れない規則です。時計資格は、その実行環境の時計を測定や証拠に使ってよいか確認することです。拒否を緩めたり一度正常に動いたりしただけでは資格確認の代わりにしません。 |
| stripchart | Windowsのw32tmで、指定した時刻サーバーとの差を繰り返し表示する読取機能です。今回使う`/stripchart`と、時刻を合わせ直す`/resync`は別の操作です。 |
| allowlist / archive-only再計算 | allowlistは保存を許可するfileの限定一覧です。archive-only再計算は、元の作業環境やDBを渡さず、ZIPだけで件数・p95・hashを計算し直す確認です。元の測定が実運用で正しかったことまで証明するものではありません。 |
| DWARF / compile unit / debuglink | DWARFは実行fileに対応する関数・変数の型や位置の説明情報です。compile unitは元のソースfileのまとまり。同名変数を取り違えないため使います。debuglinkのCRCは対応debug fileの照合用で、電子署名ではありません。 |
| uprobe / IP相対 | uprobeは実行中の指定命令の地点を一時的に観測する仕組み、IPはその命令の位置です。IP相対はそこからの距離で数値を読む方法です。今回、既知値のfixture検証後だけ使い、機密情報や全メモリは読みません。観測による負荷もあります。 |
| SCM_RIGHTS / 読取FDの受渡し | Linuxの通信口を使い、開いたfileへの参照を別processへ渡す仕組みです。今回は公開実行fileを読む参照だけを渡しました。daemonのPHCやsocketの所有情報を取得したことにはしません。 |
| dev / file inode / 同内容の置換 | devとinodeは現在のfile実体を識別する手掛かりです。内容のhashが同じでも、別fileに置き換わる場合があります。今回のreaderは前後の実体番号も比べます。別bootの同じ番号を同じfileと決めつけません。 |
| PIE / relocation / virtual address | PIEは起動するたびに配置アドレスを変えられる実行fileです。relocationは配置に合わせてアドレスを決める情報、virtual addressはプログラムから見えるアドレスです。fileの何byte目か、起動後の実アドレスと同じとは限りません。保存ELFの解析では基準位置を確かめます。 |
| pclntab / moduledata / CALL site | Goの関数名・範囲を調べる表、実行fileの配置情報、別の関数を呼ぶ命令の場所です。関数名があるだけで実行したとは分からないため、今回も静的なコード照合と実際の動作記録を分けます。 |
| interface table / literal | interface tableは共通の呼び方から実際の処理へ結ぶ表です。literalはコードに埋め込んだ文字列や数値です。時刻取得の呼出先とエラー文は経路の手掛かりになりますが、実際の応答値の証明にはなりません。 |
| 隣月buffer / partition | bufferは境界の取りこぼしなどを調べるため、対象の前後へ余分に含める入力です。partitionはfile等へ分ける単位です。月名のfileにその月の開始tripだけが入ると決めつけず、前後のfileも確認します。追加した12月入力を2023年開始の学習targetへ混ぜる意味ではありません。 |
| 飽和 / 非飽和 | 計算した補正が許された上限に達することを飽和と呼びます。非飽和は上限に達していない状態です。今回の非飽和の観測だけで、過去に上限へ達した原因が分かったことにはしません。 |
| ORM / mapper / noload | ORM（Object-Relational Mapping）はDBの行とプログラムのオブジェクトを対応させる仕組み、mapperはその対応設定です。noloadは関連するオブジェクトを自動で読まない指定です。調査時のSQLAlchemyでは非推奨で、MLflow側の使用箇所を切り分けました。 |
| TID / TGID / scheduler照会 | TIDは実行中のthreadの番号、TGIDはthreadが所属するprocessの番号です。1つのprocessに複数threadがあるため、時計を書いたTIDをexeや親へ結ぶには所属も確認します。今回の`chrt -p 番号`はschedulerの状態を読むだけで、優先度変更はしていません。 |
| wsl-bootstrap / initd services | 今回確認したDocker Desktopの起動・service管理processです。単独の時刻同期service名とは限りません。時計調整だけを止めるつもりでprocess全体を停止すると、他のserviceやcontainerにも影響し得ます。 |
| Go build情報 / 静的解析 | 実行fileに埋め込まれたコンパイラ版やmodule名を、起動せずに読む調査です。記載された関数名が見つかっても、その関数が今回の要求で実行されたことや、署名済みの出所を保証するものではありません。 |

<a id="glossary--合成時計採取の固定周期で使う用語"></a>

#### 合成時計採取の固定周期で使う用語

[固定周期/phase deadlineの手順](clock-implementation.md#clock-fixed-schedule)で使います。ここでの仮想時計の試験と、実際のPCの時計の検査は別です。

| 用語 | このプロジェクトでの意味 |
|---|---|
| fake QPC / 仮想counter | 本物のWindowsの時計を読む代わりに、試験用の整数を決まった規則で進めるものです。2時間分の値を短時間で作れても、実際に2時間観測したことにはなりません。 |
| QPC tick / frequency | counterが1増える単位と、1秒あたりに増える数です。この合成試験は1秒1,000 tickに固定しています。本物のQPCの周波数や、Linuxの時計補正値`tick=11000`とは別の値です。 |
| slot / 固定周期 | 採取を予定した1回分の枠と、その間隔です。今回は0秒、1秒、2秒…という予定を開始時に固定します。遅れても以降の予定をずらしません。配信APIのblue/greenのslotとは別の意味です。 |
| phase deadline | 観測区間の固定した終わりです。今回は各phaseの起点から1,800秒後です。終端後に届いた応答を、時間内に届いた成功へ書き換えません。 |
| wake / overshoot | 待機から戻ることと、予定時刻を過ぎて戻ることです。例えば20秒の予定へ22.5秒に戻ったら、20・21・22秒の枠は欠測にし、23秒の元の予定を待ちます。 |
| catch-up | 遅れを取り戻そうとして、過去の枠の要求をまとめて送ることです。今回の採取では行いません。欠測を隠したり、観測時刻を取り違えたりするためです。 |
| missed / late / lost_samples | missedは予定枠の要求を送れなかった記録、lateは送った要求の応答が期限を過ぎた記録、lost_samplesは不足の件数です。遅延応答も元の値を保存します。正常終了のmarkerがあっても不足0件とは限りません。 |
| 共有endpoint / 共有終端 | 前の区間の最後の記録を、次の区間の最初にも使うことです。終端をもう一度取り直しません。同じ記録が欠測/遅延なら、両方の区間に不足として伝えます。 |

<a id="glossary--原本の大量集計で使う用語"></a>

#### 原本の大量集計で使う用語

[T10のsnapshot review](capital.md#t10-snapshot-review)で使います。

| 用語 | このプロジェクトでの意味 |
|---|---|
| raw / unique / ID dedup | rawは読んだ元の行、uniqueは同じIDを1件だけ数えたもの、dedupは重複を取り除く処理です。今回のtargetは開始hourなので、同じIDが違うhourを指していたら止めます。元のZIP自体を書き換える処理ではありません。 |
| 外部ソート / sorted run / heap merge | RAMへ全件を置かず、小さなまとまりをdisk上で並べ替え、最後に順序を保って合わせる方法です。今回、同じIDを隣り合わせにして照合しました。一時fileにIDが入るため、専用directoryで扱い終了後に削除します。 |
| hour histogram / 重み付き加算 | 各1時間に何件あったかを数える表と、同hourの件数をまとめて足す方法です。7つの異なるtripなら7件、同じIDの重複なら1件を数えます。重複除去前と後の表を混同しません。 |
| 主キー / PK検索 / 全走査 | 主キーは行を区別する重複しない目印（今回はride_id）です。PK検索は辞書で目印から必要な行を探す方法、全走査は全ページを毎回読む方法です。今回、蓄積済みIDを毎回全て読むSQLを、今のchunkにあるIDから探す形へ変えました。 |
| 相関EXISTS / query plan | EXISTSは条件に合う行があるかを調べるSQLです。相関は外側の行のIDを使うこと、query planはDBがどの表をどの順で読むかの計画です。SQLの見た目だけで速いと決めず、実際の計画も確認します。 |
| SQLite VM命令数 | SQLite内部の小さな処理を何回実行したかの数です。今回、同じ10 IDを調べる仕事量が履歴件数に比例して増えないかを検査しました。命令数が少なくても、実際の応答時間や時計精度を証明したことにはなりません。 |

<a id="glossary--時計源の提出資料と原本bundleで使う用語"></a>

#### 時計源の提出資料と原本bundleで使う用語

[必要入力](clock-operations.md#clock-input-request)と[合成raw bundle](clock-implementation.md#clock-raw-bundle)で使います。

| 用語 | このプロジェクトでの意味 |
|---|---|
| source dossier / 源の資料一式 | その時計が何を基準に動き、誰が管理し、どれだけ誤差があり、どう読み取ったかを説明する資料です。候補名だけでは分からない点を原本と結び付けます。 |
| 真正性とhash | 真正性は「本当にその機器・提供元から得たか」という確認です。hashはfileの指紋なので、受け取った後の内容照合には使えますが、誰が作ったかを単独では証明できません。 |
| 不確かさinterval / 共通障害 | 不確かさintervalは値の可能な範囲です。読取や通信の誤差も含めて上下限を作ります。共通障害は、比較する2つの時計が同じ元時計に依存し、一緒に間違う可能性のことです。 |
| raw bundle / ZIP_STORED | raw bundleは元の記録をまとめた箱です。今回は4原本と目録だけのZIPにします。ZIP_STOREDは内容を圧縮せず入れる方法で、読める大きさと表現を限定するため採用しています。 |
| canonical ZIP / 排他的確定 | canonicalは並び順・日時・属性を固定した表現です。余計な隠しデータも含めbyte単位で照合します。排他的確定は、同名fileがあれば上書きせず失敗する保存方法で、以前の試行を残します。 |
