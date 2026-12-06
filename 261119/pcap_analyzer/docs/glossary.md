# PCAP Analyzerの用語集

[IP・TCP・UDP・DNSの共通定義](../../../docs/engineering/glossary.md#network)を参照してください。観測済みの保存ファイルを読み取る解析器です。

| 用語 | かんたんな説明と、この解析器での意味 |
| --- | --- |
| PCAP（packet capture）とパケットレコード | PCAPは捕捉時刻や長さとともにフレームを保存するファイル形式です。解析器は非圧縮のclassic pcap v2.4を読み、1件ずつ記録を解釈します。[入力仕様](spec.md)・[リーダー](../src/pcap_analyzer/reader.py) |
| `snaplen`、`caplen`、`wirelen` | `snaplen` はヘッダーの捕捉長上限、`caplen` はそのレコードで実際に保存した長さ、`wirelen` は記録上の元のフレーム長です。元の長さは回線全体の実測通信量とは別の値です。[長さの判定](spec.md) |
| 双方向フロー（bidirectional flow） | 同じ通信方式と両端のIPアドレス・ポートを共有するパケットのまとまりです。両方向を一つのキーにまとめて数え、TCPストリームの本文の組み立ては対象範囲外です。[フロー集計](../src/pcap_analyzer/flows.py) |
| DNS照合窓と観測の曖昧さ | 対応する問い合わせと応答を探す時間範囲です。候補が一意にならない場合や期限内に応答が見つからない場合を区別します。捕捉されていない通信もあり得るため、未応答は捕捉ファイル上の判定です。[観測限界](dns_observation_limit.md)・[窓の試験](../tests/test_dns_windows.py) |
| `truncated` と `complete=false` | `truncated` は最後まで読めたレコードの中で、フレームが必要な長さまで捕捉されていないなどの分類です。`complete=false` は上限や不完全なファイルなどで解析全体が途中までしか完了していないことを示します。[終了と分類の仕様](spec.md) |
