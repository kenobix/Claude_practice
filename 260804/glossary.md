# 機械学習・深層学習の演習用語集

[共通の機械学習用語](../docs/engineering/glossary.md#ml)と[ロードマップ](roadmap.md)を参照してください。各演習で初めて出てくる仕組みを、試せる例とともにまとめます。

| 用語 | かんたんな説明と演習例 |
| --- | --- |
| 回帰（regression）と分類（classification） | 回帰は数値、分類はクラスを予測する課題です。Stage 1では線形回帰と、名前に「回帰」が付いていても分類に使うロジスティック回帰を比べます。[回帰](stage01/01_scratch_linear_regression.py)・[分類](stage01/03_logistic_regression_evaluation.py) |
| 決定木（decision tree）とアンサンブル（ensemble） | 決定木は条件で枝分かれしながら予測します。アンサンブルは複数のモデルの予測を組み合わせます。Stage 2では複数のモデルを並行に作って集約するバギングと、弱点を補うように順に作るブースティングを比べます。[比較演習](stage02/02_ensemble_bagging_boosting.py) |
| クラスタリング（clustering）と次元削減（dimensionality reduction） | クラスタリングは正解クラスを渡さずに似たデータをまとめます。次元削減はデータをより少ない軸などで表し直します。Stage 3ではk-meansと主成分分析（PCA、Principal Component Analysis）などを試します。[クラスタリング](stage03/01_kmeans_ward.py)・[次元削減](stage03/02_pca_svd_tsne_mds.py) |
| MLP（Multilayer Perceptron、多層パーセプトロン）とCNN（Convolutional Neural Network、畳み込みニューラルネットワーク） | MLPは全結合層などを重ねます。CNNは近くの画素などに同じ重みを繰り返し使う畳み込みを含みます。[Stage 4のMLP](stage04/02_scratch_mlp_backprop.py)・[Stage 5のCNN](stage05/01_conv_pooling_basics.py) |
| IoU（Intersection over Union）とNMS（Non-Maximum Suppression） | IoUは二つの領域について「重なった面積 ÷ 両領域を合わせた面積」を求めます。物体検出のNMSでは、重なりの大きい候補のうち低スコアのものを抑えます。[Stage 6の演習](stage06/01_iou_nms.py) |
| RNN（Recurrent Neural Network、再帰型ニューラルネットワーク） | 前の位置の状態を次の入力とともに使って系列を処理するネットワークです。Stage 7で基本のRNNや状態の更新を制御するLSTM・GRUを比べ、Stage 8では[Attention](../docs/engineering/glossary.md#search)を使う構成へ進みます。[RNNの比較](stage07/02_rnn_lstm_gru_comparison.py)・[Attention](stage08/01_scratch_attention.py) |
| 生成モデル（generative model） | 学習したデータの特徴をもとに新しい例を作るモデルです。Stage 9では潜在変数を使うVAE（Variational Autoencoder）、画像を作るモデルと、実物と生成例を見分けるモデルを競わせるGAN（Generative Adversarial Network）、ノイズから段階的に戻す拡散モデルを扱います。[VAEとGAN](stage09/04_vae_vs_gan_project.py)・[拡散の演習](stage09/03_diffusion_scratch.py) |
| LoRA（Low-Rank Adaptation） | 元の重みを固定し、小さい行列の積で表す更新を学習する方法です。Stage 10ではLoRAでモデルを適応させる方法と、推論時に資料を渡す[RAG](../docs/engineering/glossary.md#search)を比較します。[比較演習](stage10/04_lora_vs_rag_project.py) |
| プルーニング（pruning）と知識蒸留（knowledge distillation） | プルーニングは重みや層などの一部を除く方法です。知識蒸留は教師モデルの出力などを使って別の生徒モデルを学習させます。Stage 11では[量子化](../docs/engineering/glossary.md#ml)も別の演習で試します。[プルーニング](stage11/01_pruning.py)・[蒸留](stage11/03_knowledge_distillation.py) |
| 強化学習（reinforcement learning） | 環境の中で行動し、得られる報酬をもとに行動の選び方を学びます。Stage 12のQ学習とSARSAでは、状態でどの行動を選ぶと将来の報酬が見込めるかを表にして更新します。[固定環境の演習](stage12/02_qlearning_sarsa_frozenlake.py) |
| 幅優先探索と深さ優先探索（BFS / DFS） | Breadth-First Searchは開始点に近い段階から、Depth-First Searchは一つの経路を先に深くたどります。Stage 13では迷路の探索順を比較します。[迷路の演習](stage13/01_bfs_dfs_maze.py) |
| FFT（Fast Fourier Transform、高速フーリエ変換）とスペクトログラム（spectrogram） | FFTは時間に沿った信号から周波数ごとの成分を効率よく求める計算です。スペクトログラムはその成分が時間とともにどう変わるかを並べた表現です。[Stage 14の音声演習](stage14/02_spectrogram_mfcc.py) |
