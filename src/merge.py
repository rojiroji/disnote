import os
import sys
import common
import csv
import json
import pathlib
import shutil
from dateutil.parser import parse
from dateutil.parser import ParserError
from dateutil.relativedelta import relativedelta
import codecs
import hashlib
from datetime import datetime, timezone
from janome.tokenizer import Tokenizer

logger = common.getLogger(__file__)

CONFIG_WORK_KEY = "merge"
# 読み候補は大文字IDにして、モデルごとの通常候補と区別する
READING_ENGINE_IDS = {
    "t": "T",
    "b": "B",
    "s": "S",
    "m": "M",
}
# 単語辞書で変換した候補のエンジンID（モデルごとに数字を割り当てる）
DICTIONARY_ENGINE_IDS = {
    "t": "1",
    "b": "2",
    "s": "3",
    "m": "4",
    "l": "5",
}

class CcfoliaLogFormatError(ValueError):
    pass


# 入力音声ごとの話者情報と、出力ファイルの識別に使うプロジェクトハッシュを作成する
def createProjectData(input_files):
    # 入力ファイル名をソート（引数の順番だけ違う場合にファイル名を揃えるため）
    input_files.sort()
    personal_data = {}
    join_hash = ""
    for input_file in input_files:
        config = common.readConfig(input_file)
        file_hash = config["DEFAULT"].get("hash")
        join_hash += file_hash + "_"  # 出力ファイル用のハッシュ値を、入力ファイルから決定する

        key = common.getFileNameWithoutExtension(input_file)
        personal_data[key] = {
            "orgfile": os.path.basename(input_file),
            "hash": file_hash,
            "name": key,
            "displayname": key,
            "show": "true",
        }

    # 出力ファイル用のハッシュ値
    project_hash = hashlib.md5(join_hash.encode()).hexdigest()
    return personal_data, project_hash


# 単一ファイルか複数ファイルかに応じて、出力ファイル名と元になるメディアファイルを決定する
def getOutputNames(arg_files, basedir, project_hash):
    # 出力するファイル名の決定
    if len(arg_files) == 1:
        # 1つのファイルを元に解析されていた場合は、そのファイルを使う
        basefilename = common.getFileNameWithoutExtension(arg_files[0]) + "_disnote"
        mixed_mediafile = arg_files[0]
    else:
        # ファイル名はハッシュ値の先頭8文字だけ採用（まあ被らないでしょう…）
        basefilename = project_hash[:8] + "_disnote"
        mixed_mediafile = os.path.join(basedir, basefilename + ".mp3")
    return basefilename, mixed_mediafile


# 単一メディアなら動画かどうかを判定し、複数メディアなら混合MP3を作成する
def prepareMixedMedia(input_files, arg_files, basedir, basefilename, mixed_mediafile):
    mixed_media_ismovie = False
    created_mixed_media = False
    # MIXされたメディアファイルの作成
    if len(arg_files) == 1:
        # 1つのファイルを元に解析されていた場合は、そのファイルをそのまま使う
        try:
            ffprobe_result = common.getFileFormat(mixed_mediafile)
            streams = json.loads(ffprobe_result)
            for stream in streams["streams"]:
                if stream["codec_type"] == "video":  # 動画ファイルかどうかをチェック
                    mixed_media_ismovie = True
                    break
        except Exception as e:
            logger.info(e)
            logger.error("{}のフォーマット確認中にエラー。".format(mixed_mediafile))
    else:
        # 複数ファイルの場合はffmpegでmixする
        mixed_mediafile = os.path.join(basedir, basefilename + ".mp3")
        option_input = "".join(' -i "{}" '.format(input_file) for input_file in input_files)
        if os.path.exists(mixed_mediafile):
            logger.info("最終結果ファイル(mp3)出力（既に存在するためスキップ）")
        else:
            logger.info("最終結果ファイル(mp3)出力開始")
            common.logForGui(logger, "merge_mp3")
            common.runSubprocess(
                '{} {}  -y -filter_complex "amix=inputs={}:duration=longest:dropout_transition=0:normalize=0" "{}" '.format(
                    common.getFfmpegCommand(),
                    option_input, len(input_files), mixed_mediafile
                )
            )
        created_mixed_media = True
    return mixed_mediafile, mixed_media_ismovie, created_mixed_media


# 各音声の認識結果CSVを読み込み、単語辞書を適用して時系列順にまとめる
def mergeRecognitionResults(input_files, personal_data):
    # 認識結果ファイル(csv)を読み込んでマージする
    whispermodelname = common.getWhisperModel()
    tokenizer = Tokenizer()  # 全候補で共有し、読み候補の形態素解析に使う
    dictionary_files = common.getSysArgs().dictionaries or []  # 未指定なら辞書なし
    word_dict = loadWordDictionaries(dictionary_files)

    result_map = {}
    for input_file in input_files:
        recognize_result_file = common.getRecognizeResultFileWhisper(input_file)
        count = mergeRecognizeResult(
            recognize_result_file,
            result_map,
            whispermodelname[0],
            tokenizer,
            word_dict,
        )  # tiny,base,small,medium,largeのいずれかの先頭1文字（小文字）
        if count <= 0:
            key = common.getFileNameWithoutExtension(input_file)
            personal_data.pop(key, None)  # 発言がない人物は話者一覧から外す

    results = list(result_map.values())
    results.sort(key=lambda row: int(row[2]))  # 3列目（発話タイミング）でソート
    return results


# 結果の表示順に依存しない行IDを作成する
def createAudioRowId(row):
    source = "|".join(str(row[index]) for index in range(0, min(4, len(row))))
    return "audio_" + hashlib.sha256(source.encode("utf-8")).hexdigest()


# ココフォリアのメッセージを、音声結果とは独立した話者と発話に変換する
def mergeCcfoliaLog(results, personal_data, log_file, recording_start, audio_row_ids=None):
    with open(log_file, "r", encoding="utf-8-sig") as file:
        log_data = json.load(file)
    if not isinstance(log_data, dict) or not isinstance(log_data.get("messages"), list):
        raise CcfoliaLogFormatError("ココフォリアログのmessagesは配列で指定してください")

    start = recording_start.astimezone(timezone.utc)
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    delta = start - epoch
    start_ms = (delta.days * 86400 + delta.seconds) * 1000 + delta.microseconds // 1000
    audio_row_ids = list(audio_row_ids or [createAudioRowId(row) for row in results])
    merged_rows = list(zip(results, audio_row_ids))
    merged_personal_data = dict(personal_data)
    speaker_keys = {}
    ccfolia_counts = {}
    for index, message in enumerate(log_data["messages"], 1):
        if not isinstance(message, dict):
            raise CcfoliaLogFormatError("ココフォリアログのmessages[{}]はオブジェクトではありません".format(index - 1))
        name, text, created_at = message.get("name"), message.get("text"), message.get("createdAt")
        if not isinstance(name, str) or not name or not isinstance(text, str) or type(created_at) is not int:
            raise CcfoliaLogFormatError("ココフォリアログのmessages[{}]のname、text、createdAtが不正です".format(index - 1))
        extend = message.get("extend")
        roll = extend.get("roll") if isinstance(extend, dict) else None
        roll_result = roll.get("result") if isinstance(roll, dict) else None
        if isinstance(roll_result, str) and roll_result:
            text = "{}\n{}".format(text, roll_result) if text else roll_result

        if name not in speaker_keys:
            speaker_hash = "ccfolia_" + hashlib.sha256(name.encode("utf-8")).hexdigest()
            key = speaker_hash
            while key in merged_personal_data:
                key += "_"
            speaker_keys[name] = key
            merged_personal_data[key] = {
                "orgfile": os.path.basename(log_file),
                "hash": speaker_hash,
                "name": name,
                "displayname": name,
                "show": "true",
                "ccfoliaChannels": {},
            }
        row_id_source = "{}|{}|{}".format(name, created_at, ccfolia_counts.get((name, created_at), 0))
        ccfolia_counts[(name, created_at)] = ccfolia_counts.get((name, created_at), 0) + 1
        row_id = "ccfolia_" + hashlib.sha256(row_id_source.encode("utf-8")).hexdigest()
        # channelNameは行ごとに異なるため、話者ではなく行IDに紐づける
        channel_name = message.get("channelName")
        if isinstance(channel_name, str):
            merged_personal_data[speaker_keys[name]]["ccfoliaChannels"][row_id] = channel_name
        merged_rows.append((
            [speaker_keys[name], "", str(created_at - start_ms), "0", "C", text],
            row_id,
        ))

    merged_rows.sort(key=lambda item: int(item[0][2]))
    return (
        [row for row, _ in merged_rows],
        merged_personal_data,
        [row_id for _, row_id in merged_rows],
    )


# マージ済みの認識結果をUTF-8のCSVとして出力する
def writeMergedCsv(basedir, basefilename, results, personal_data=None):
    # csvファイル出力
    merged_csv_file = os.path.join(basedir, basefilename + ".csv")
    logger.info("最終結果ファイル(csv)出力開始")
    with common.openCsvForWriting(merged_csv_file) as file:
        writer = csv.writer(file, quoting=csv.QUOTE_ALL)
        writer.writerow([
            "話者", "ファイル", "時間（ミリ秒）", "長さ(ミリ秒)",
            "音声認識エンジン", "候補1", "候補2", "候補3",
            "候補4", "候補5", "候補6",
        ])  # ヘッダ
        if personal_data is None:
            writer.writerows(results)
        else:
            for result in results:
                csv_result = list(result)
                person = personal_data.get(csv_result[0])
                if person is not None:
                    csv_result[0] = person["name"]
                writer.writerow(csv_result)


# Craig形式のinfo.txtから録音開始日時を読み取る。取得できなければNoneを返す
def readBaseDate(basedir):
    # Craigのinfo.txtを探す
    try:
        info_file = os.path.join(basedir, "info.txt")
        with open(info_file, "r", encoding="utf-8") as file:
            for line in file:
                segment = line.split("\t")
                if len(segment) > 1 and segment[0] == "Start time:":  # 開始時刻があれば読む
                    return parse(segment[1])
    except ParserError:
        logger.info("　info.txtのStart time: parse失敗")
    except FileNotFoundError:
        logger.info("　info.txtなし")
    except Exception:
        logger.info("　info.txtの読み込み失敗")
    return None


# 出力HTML・ブラウザー表示で使用するJavaScript変数を文字列として組み立てる
def buildMergedJavaScript(results, personal_data, project_hash, mixed_mediafile,
                          basedir, mixed_media_ismovie, base_date, row_ids=None,
                          legacy_audio_row_ids=None):
    # JavaScriptの変数部分を作成
    # HTMLのscript要素内で文字列をタグや改行として解釈させない
    results_json = json.dumps(results, indent=4, ensure_ascii=False)
    personal_json = json.dumps(personal_data, indent=4, ensure_ascii=False)
    for separator in ("<", "\u2028", "\u2029"):
        escaped = "\\u{:04x}".format(ord(separator))
        results_json = results_json.replace(separator, escaped)
        personal_json = personal_json.replace(separator, escaped)
    merged_js = "results = {};\n".format(results_json)
    merged_js += "rowIds = {};\n".format(
        json.dumps(row_ids or [createAudioRowId(row) for row in results], ensure_ascii=False)
    )
    merged_js += "legacyAudioRowIds = {};\n".format(
        json.dumps(legacy_audio_row_ids or [], ensure_ascii=False)
    )
    merged_js += "personalData = {};\n".format(
        personal_json
    )
    merged_js += 'projectHash = "{}";\n'.format(project_hash)
    merged_js += 'mixedMediafile = "{}";\n'.format(
        pathlib.Path(mixed_mediafile).relative_to(basedir)
    )
    merged_js += "mixedMediaIsMovie = {};\n".format(
        "true" if mixed_media_ismovie else "false"
    )
    merged_js += 'version = "{}";\n'.format(common.getVersion())

    if base_date:
        base_date += relativedelta(hours=+9)
        merged_js += "baseDate=new Date({},{},{},{},{},{});\n".format(
            base_date.year,
            base_date.month,
            base_date.day,
            base_date.hour,
            base_date.minute,
            base_date.second,
        )
    return merged_js


# 結果データを埋め込んだHTMLと、GUIが読み込むJavaScriptをUTF-8で出力する
def writeHtmlAndJavaScript(basedir, basefilename, merged_js):
    # index.htmlのオリジナル読み込み
    with open("src/index.html", "r", encoding="utf-8") as file:
        index_data = file.read()

    # index.html の値の部分を置換
    default_title = basefilename.replace("_disnote", "")
    index_data = index_data.replace("TITLE", default_title).replace("RESULTS", merged_js)

    # index.html書き込み
    htmlfile = os.path.join(basedir, basefilename + ".html")
    with open(htmlfile, "w", encoding="utf-8", newline="") as file:
        file.write(index_data)

    # htmlファイルなどをコピー
    # shutil.copyfile("src/index.html", os.path.join(basedir, "index.html"))
    shutil.copytree(
        "src/htmlfiles", os.path.join(basedir, "htmlfiles"), dirs_exist_ok=True
    )

    # jsファイル書き込み(GUI版で使う)
    jsfile = os.path.join(basedir, basefilename + ".js")
    with open(jsfile, "w", encoding="utf-8", newline="") as file:
        file.write(merged_js)
    return jsfile


# 再生対象のメディアファイル一覧をM3U8プレイリストとして出力する
def writePlaylist(basedir, basefilename, results):
    # プレイリスト作成(ファイルパスだけ書く)
    logger.info("最終結果ファイル(m3u8)出力開始")
    with open(
        os.path.join(basedir, basefilename + ".m3u8"),
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        for line in results:
            file.write(line[1])
            file.write("\n")


# マージ処理の完了をGUIへ通知し、生成したファイル一覧をログへ出力する
def logMergeResult(jsfile, basefilename, created_mixed_media):
    # 終了ログ
    common.logForGui(logger, "merge_end", info={"result": os.path.abspath(jsfile)})
    logger.info("すべての処理が完了しました！")
    logger.info("【出力ファイル】")
    logger.info("　{}.html".format(basefilename))
    logger.info("　{}.js".format(basefilename))
    logger.info("　{}.csv".format(basefilename))
    logger.info("　{}.m3u8".format(basefilename))
    if created_mixed_media:
        logger.info("　{}.mp3".format(basefilename))


# 結果マージの各処理を順番に呼び出し、すべての出力ファイルを生成する
def main(input_files, arg_files):
    logger.info("5. 結果マージ開始")
    basedir = os.path.dirname(arg_files[0])

    personal_data, project_hash = createProjectData(input_files)
    basefilename, mixed_mediafile = getOutputNames(arg_files, basedir, project_hash)
    mixed_mediafile, mixed_media_ismovie, created_mixed_media = prepareMixedMedia(
        input_files, arg_files, basedir, basefilename, mixed_mediafile
    )

    results = mergeRecognitionResults(input_files, personal_data)
    # ファイルパスを相対パスにする
    for line in results:
        line[1] = str(pathlib.Path(line[1]).relative_to(basedir))

    args = common.getSysArgs()
    if (args.recording_start is None) != (args.ccfolia_log is None):
        raise ValueError("--recording-start と --ccfolia-log は両方指定してください")
    audio_row_ids = [createAudioRowId(row) for row in results]
    legacy_audio_row_ids = list(audio_row_ids)
    html_results, html_personal_data, html_row_ids = results, personal_data, audio_row_ids
    if args.recording_start is not None:
        try:
            html_results, html_personal_data, html_row_ids = mergeCcfoliaLog(
                results, personal_data, args.ccfolia_log, args.recording_start, audio_row_ids
            )
        except json.JSONDecodeError as exc:
            common.logForGui(logger, "error", info={
                "message": "ココフォリアログのJSON形式が不正です（{}行{}列）。ココフォリアログファイルを確認してください。".format(
                    exc.lineno, exc.colno
                )
            })
            raise
        except (CcfoliaLogFormatError, UnicodeDecodeError) as exc:
            message = str(exc) if isinstance(exc, CcfoliaLogFormatError) else (
                "ココフォリアログをUTF-8として読み込めません。ココフォリアログファイルを確認してください。"
            )
            common.logForGui(logger, "error", info={"message": message})
            raise
    writeMergedCsv(basedir, basefilename, html_results, html_personal_data)

    logger.info("最終結果ファイル(html)出力開始")
    base_date = readBaseDate(basedir)
    merged_js = buildMergedJavaScript(
        html_results,
        html_personal_data,
        project_hash,
        mixed_mediafile,
        basedir,
        mixed_media_ismovie,
        base_date,
        html_row_ids,
        legacy_audio_row_ids,
    )
    jsfile = writeHtmlAndJavaScript(basedir, basefilename, merged_js)
    writePlaylist(basedir, basefilename, results)
    logMergeResult(jsfile, basefilename, created_mixed_media)

# 文字列が整数かどうかの判定
def isInt(s):  # 整数値を表しているかどうかを判定
    try:
        int(s, 10)  # 文字列を実際にint関数で変換してみる
    except ValueError:
        return False
    else:
        return True

# 認識結果ファイル(csv)を読み込んでマージする(行数を返す)
def mergeRecognizeResult(recognize_result_file, resultMap, engine, tokenizer, word_dict):
    TEXT_INDEX = 5
    try:
        logger.debug("認識結果ファイル：{}".format(os.path.basename(recognize_result_file)))
        colcount = 0
        with common.openCsvForReading(recognize_result_file) as f:
            rows = csv.reader(f)
            colcount += 1

            for row in rows:
                audio_file = row[
                    1
                ]  # 2列目（音声ファイル名(分割したファイル）をキーにする。バージョンによって拡張子が異なるので拡張子以降は省略）
                ppos = audio_file.rfind(".")
                key = audio_file[0:ppos]
                # 候補1の読みを追加し、さらに単語辞書で変換した結果を新しい候補1にする
                # （元の候補1と読みは、候補2と候補3にずれる）。エンジンIDも対応させる
                candidate_count = len(row) - TEXT_INDEX
                reading = toHiragana(row[TEXT_INDEX], tokenizer)
                converted = convertWithDictionary(row[TEXT_INDEX], tokenizer, word_dict)
                row.insert(TEXT_INDEX + 1, reading)
                row.insert(TEXT_INDEX, converted)
                engineStr = (
                    DICTIONARY_ENGINE_IDS[engine]
                    + engine
                    + READING_ENGINE_IDS[engine]
                    + engine * (candidate_count - 1)
                )
                
                isFormatError = False
                for rownum in [2,3,4]: # 3,4,5列目には数字が入っている。稀にファイル書き込みがおかしくて変な値が入っていることがある
                    try:
                        if isInt(row[rownum]) == False: 
                            logger.info("フォーマットエラー(ValueError)：{} {}:{}".format(os.path.basename(recognize_result_file),colcount,rownum))
                            isFormatError = True
                    except IndexError:
                        logger.info("フォーマットエラー(IndexError)：{} {}:{}".format(os.path.basename(recognize_result_file),colcount,rownum))
                        isFormatError = True
                        continue

                
                if isFormatError:
                    continue
                    
                if key in resultMap.keys():
                    if len(row[TEXT_INDEX]) <= 0:
                        continue
                    del row[0:TEXT_INDEX]  # 認識結果は6列目以降にある。認識結果以外の要素を削除

                    dst_result = resultMap[key]
                    dst_result[TEXT_INDEX:TEXT_INDEX] = row  # 認識結果を混ぜる
                    dst_result[4] = engineStr + dst_result[4]
                else:
                    row[4] = engineStr
                    resultMap[key] = row

            return rows.line_num

    except FileNotFoundError:
        logger.info(
            "認識結果ファイルなし（スキップ）：{}".format(os.path.basename(recognize_result_file))
        )

    return 0


def kanaToHiragana(text):
    # カタカナ(ァ〜ヶ)だけをひらがなに変換する。それ以外の文字はそのまま
    return "".join(
        chr(ord(char) - 0x60) if "\u30a1" <= char <= "\u30f6" else char
        for char in text
    )


def tokenizeWithReading(text, tokenizer):
    # 形態素解析して、(表層形, ひらがなの読み, 品詞情報) のリストを返す
    result = []
    for token in tokenizer.tokenize(text):
        # 辞書にない語は読みが "*" になるので、表層形をそのまま読みとして使う
        reading = token.reading if token.reading != "*" else token.surface
        result.append(
            (token.surface, kanaToHiragana(reading), token.part_of_speech.split(","))
        )
    return result


def isJoinedToPrevious(prev_pos, pos):
    # 形態素が直前の形態素と一体の語（活用語尾・複合名詞など）かどうかを判定する
    # 一体の語の途中は、単語辞書の一致の開始位置・終了位置にしない
    if pos[0] == "助動詞" and prev_pos[0] in ("動詞", "形容詞", "助動詞"):  # 食べ|ます、行っ|た など
        return True
    if pos[0] == "助詞" and pos[1] == "接続助詞" and prev_pos[0] in ("動詞", "形容詞", "助動詞"):
        return True  # 食べ|て など
    if pos[0] == "動詞" and pos[1] == "非自立":  # 食べ|て|いる など
        return True
    if pos[0] == "名詞" and pos[1] in ("接尾", "非自立"):
        return True
    if prev_pos[0] == "接頭詞":
        return True
    if prev_pos[0] == "名詞" and pos[0] == "名詞":  # 複合名詞
        return True
    return False


def toHiragana(text, tokenizer):
    # 形態素ごとの読みをつなぎ、ひらがなに変換する
    return "".join(reading for _, reading, _ in tokenizeWithReading(text, tokenizer))


def loadWordDictionaries(dictionary_files):
    # 複数の単語辞書を読み込んで統合する。同じ読みがあれば、後に指定した辞書を優先する
    word_dict = {}
    for dictionary_file in dictionary_files:
        word_dict.update(loadWordDictionary(dictionary_file))
    return word_dict


def loadWordDictionary(dictionary_file):
    # 単語辞書(CP932またはUTF-8 BOM付きのcsv)を読み込み、{読み(ひらがな): 単語}を返す
    # 1列目が読み(ひらがな/カタカナ)、2列目が単語、1行目はヘッダ
    word_dict = {}
    try:
        with common.openCsvForReading(dictionary_file) as f:
            rows = csv.reader(f)
            next(rows, None)  # ヘッダ行を読み飛ばす
            for row in rows:
                if len(row) < 2:
                    continue
                reading = kanaToHiragana(row[0].strip())
                word = row[1].strip()
                if reading and word:
                    word_dict[reading] = word
        logger.info("単語辞書読み込み：{}件".format(len(word_dict)))
    except FileNotFoundError:
        logger.info("単語辞書なし（スキップ）：{}".format(dictionary_file))
    return word_dict


def convertWithDictionary(text, tokenizer, word_dict):
    # 候補1を形態素に分け、読みが単語辞書に一致する連続した形態素を辞書の単語に置き換える
    if not word_dict:
        return text
    max_len = max(len(reading) for reading in word_dict)
    tokens = tokenizeWithReading(text, tokenizer)
    # 語の途中(一体の語の内部)では、一致の開始・終了をしないための境界判定
    is_boundary_before = [True] + [
        not isJoinedToPrevious(tokens[k - 1][2], tokens[k][2])
        for k in range(1, len(tokens))
    ]
    result = []
    i = 0
    while i < len(tokens):
        # 語の境界から始まり、語の境界で終わる範囲のうち、最も長く一致するものを探す(長い読みを優先)
        matched_end = None
        matched_word = None
        joined = ""
        if is_boundary_before[i]:
            for j in range(i, len(tokens)):
                joined += tokens[j][1]
                if len(joined) > max_len:
                    break
                is_word_end = j + 1 == len(tokens) or is_boundary_before[j + 1]
                if is_word_end and joined in word_dict:
                    matched_end = j + 1
                    matched_word = word_dict[joined]
        if matched_end is not None:
            result.append(matched_word)
            i = matched_end
        else:
            result.append(tokens[i][0])
            i += 1
    return "".join(result)


# 直接起動した場合
if __name__ == "__main__":
    if len(sys.argv) < 2:
        logger.error("ファイルが指定されていません")
        sys.exit(1)

    index = 1
    l = list()
    while index < len(sys.argv):
        l.append(sys.argv[index])
        index += 1

    main(l)
