# DisNOTE
録音からテキストを書き出すツール"DisNOTE"

# 使い方
Python 3.9.x で動作確認
> pip install inaSpeechSegmenter ffmpeg-python SpeechRecognition mutagen requests 
> 
> python src/all.py \<audiofile1\> \<audiofile2\> \<audiofile3\> ...

PATHを通した先に[ffmpeg](https://ffmpeg.org/)を配置しておくこと。

Whisperの認識結果は、前の発話の終了から次の発話の開始までが2秒以内で、
連結後の長さが30秒以内であれば、繰り返し連結します。再生用音声も連結後の区間で切り出します。
連結時はテキストの間に句点を追加しますが、前のテキストが記号で終わる場合は追加しません。
既に認識完了したデータには適用されないため、再認識が必要です。

# 使い道
動画での説明（どちらも内容は同じ）
* [ニコ動](https://www.nicovideo.jp/watch/sm40607027)
* [Youtube](https://www.youtube.com/watch?v=D29kyC-2mNk)

# GUIの単語辞書
音声認識画面の「辞書」タブで、GUIのカレントディレクトリにある `dict` フォルダ内のCSVファイルを選択できます。新しい辞書は初期状態で有効です。設定はチェック変更時にプロジェクトごとに保存され、すべて無効にすると辞書を使用しません。音声認識が完了すると、そのとき指定した辞書ファイル名もプロジェクトに記録され、次回起動時に読み込まれます。

コマンドラインから起動する場合、`--dictionaries` でCSVファイルを指定しなければ辞書を使用しません。

# ココフォリアログの読み込み
`--recording-start` に録音開始日時、`--ccfolia-log` にココフォリアのJSONログを指定すると、
HTML、JS、CSVの発話一覧にログを時系列で追加します。両方を指定してください。
日時はISO 8601形式で、タイムゾーンを省略すると日本時間（UTC+09:00）として扱います。
GUIでは拡張子 `.json` のファイルを指定してください。JSONの構文やログ形式が不正な場合はエラーを表示します。

```powershell
python src/all.py --files "audio.wav" --recording-start "2026-11-23T21:00:00+09:00" --ccfolia-log "log.json"
```

ログのテキストには単語辞書を適用せず、個別の音声は付きません。録音開始前のメッセージも負の相対時間で表示します。
M3U8には、音声ファイルが対応しないログ行を追加しません。

# フリーソフトとして
プログラミングの知識がない人向けに、PyInstallerでバイナリにしたものをWindows用フリーソフトとして公開している。

[公開先](https://roji3.jpn.org/disnote/)

ffmpegを用意した上で、DisNOTE.batに音声ファイルをドラッグ＆ドロップすることで起動する。
インストール方法などは上記の動画で説明している。

Readme.txtはフリーソフトとしてのDisNOTEのReadme、README.md（このファイル）は開発者向けのReadmeである。

# 認識APIについて
内部で[Speech API](https://console.cloud.google.com/apis/library/speech-json.googleapis.com?project=black-dragon-324616)を呼び出している。
そのため、起動する前にSpeech APIの利用規約を参照すること。
* [Google Speech API Terms of Service](https://console.cloud.google.com/tos?id=speech&project=black-dragon-324616&supportedpurview=project)
* [Google APIs Terms of Service](https://console.cloud.google.com/tos?id=universal&project=black-dragon-324616&supportedpurview=project)

Speech APIについては次の記事を参考にした。https://qiita.com/lethe2211/items/7c9b1b82c7eda40dafa9

[Speech-to-Text](https://cloud.google.com/speech-to-text)とは別物（っぽい）ので注意。

# Pull requestについて
Wikiに設計メモ書いてるので参考にしてください。待ってる。
