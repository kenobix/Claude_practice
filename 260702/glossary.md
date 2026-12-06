# 生成AI連携ブロックチェーン実験の用語集

[ハッシュの共通定義](../docs/engineering/glossary.md#network)と[分散システムの共通用語](../docs/engineering/glossary.md#distributed)を参照してください。

| 用語 | かんたんな説明と、この実験での用途 |
| --- | --- |
| ブロックチェーン（blockchain） | ブロックに前のブロックのハッシュを含め、順につなぐ記録の構造です。自作版はPythonでチェーンを検査します。運用上の改ざん耐性には、どの履歴を正当と決めるかも関わります。[自作チェーン](blockchain/blockchain.py) |
| PoW（Proof of Work、作業の証明）とnonce | PoWは計算による条件を満たしたことを示す方式です。自作版ではnonceという試行値を変え、ハッシュが難易度条件を満たすブロックを探します。[ブロック実装](blockchain/block.py) |
| スマートコントラクト（smart contract） | ブロックチェーン上で、定めた規則に沿って処理するプログラムです。ここではHardhatのテスト環境でトークンや記録用のコントラクトを試します。[トークンの試験](hardhat/test/PracticeToken.test.js)・[来歴の試験](hardhat/test/ProvenanceRegistry.test.js) |
| オラクル（blockchain oracle）と来歴（provenance） | オラクルはチェーン外の情報をコントラクトが扱うための経路です。この実験ではスクリプトがAIの審査結果を外で取得し、その記録をハッシュで照合します。照合できるのは登録された内容との一致です。[実験スクリプト](hardhat/scripts/oracleDemo.js) |
