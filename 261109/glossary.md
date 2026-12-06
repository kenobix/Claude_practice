# ローカルAIと生成実験の用語集

[推論と量子化](../docs/engineering/glossary.md#ml)、[言語モデルの共通用語](../docs/engineering/glossary.md#search)も参照してください。

| 用語 | かんたんな説明と実験での用途 |
| --- | --- |
| ローカル推論とAPIプロバイダー | ローカル推論は手元の実行環境でモデルを動かします。APIプロバイダーを使う場合は、通信先のサービスがモデルを実行します。開発ツールが同じでも、設定した呼出先によって使う資源や計測範囲が変わります。[開発ツールの検証](coding_tools.md) |
| VRAM（Video Random Access Memory）とオフロード（offload） | VRAMはGPUが使うメモリです。この記録でのGPUへのオフロードは、推論の一部をGPU側へ移すことです。モデル、入力長、CPUやGPUへの割当は推論条件の一部です。[GPU割当と推論](environment.md) |
| ワークフロー（workflow） | 画像の入力、モデル、画像化、保存などの処理のつながりです。ComfyUIでは処理をノードで表し、実験に使った条件と出力を照合します。[画像生成の比較](image_experiments.md) |
| Text-to-Image（T2I）とImage-to-Video（I2V） | T2Iはテキストから画像を生成し、I2Vは元の画像を条件に動画を生成します。画像編集の実験は参照画像に変更を加える課題として記録されています。[画像の実験](image_experiments.md)・[動画の実験](video_experiments.md) |
