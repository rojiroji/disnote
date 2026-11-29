let rec_canceled = false; // キャンセルした
let dictionarySaving = false;
let ccfoliaSaving = false;
let engineErrorMessage = "";

$(function () {
  $("#recognize_tabs").tabs({ heightStyle: "auto" });
  let url = new URL(window.location.href);
  let params = url.searchParams;
  const newVersion = params.get("newVersion");
  console.log("param:newVersion=" + newVersion);
  if (newVersion) {
    $("#newVersion").css("display", "inline");
  }

  $("#recognize").dialog({ // 認識設定
    autoOpen: false,
    modal: true,
    title: "音声認識",
    buttons: [
      {
        id: "start_recognize",
        text: "音声認識開始",
        click: async function () {
          const whispermodel = $("#whispermodel").val();
          const ccfoliaSettings = getCcfoliaFormSettings();
          if (ccfoliaSettings.enabled &&
              (!ccfoliaSettings.recording_start || !ccfoliaSettings.ccfolia_log.trim())) {
            alert("ココフォリアログの開始時刻とログファイルを設定してください。");
            return;
          }
          if (ccfoliaSettings.enabled && !isCcfoliaJsonFile(ccfoliaSettings.ccfolia_log)) {
            alert("ココフォリアログにはJSONファイルを指定してください。");
            return;
          }
          engineErrorMessage = "";
          rec_canceled = false;
          $("#start_recognize").prop("disabled", true);//二度押し防止 
          $("#cancel_recognize").prop("disabled", true);//二度押し防止 
          $("#dictionary_list input").prop("disabled", true);
          setCcfoliaControlsDisabled(true);
          $("#recognize_initialized").text("音声認識の準備中…（しばらくお待ちください）");

          rec_progress = {}; // 進捗リセット
          rec_process_running = true; // プロセス起動中のフラグを立てる
          updateCuiProgress("音声認識準備中");
          $("body").css("cursor", "wait"); // カーソルを待ち状態に
          try {
            await window.api.recognizeProject(projectid, whispermodel, ccfoliaSettings); // 認識開始
          } catch (err) {
            console.error(err);
            alert("音声認識を開始できませんでした。辞書フォルダとログを確認してください。");
            rec_process_running = false;
            $("#start_recognize, #cancel_recognize, #dictionary_list input").prop("disabled", false);
            setCcfoliaControlsDisabled(false);
            $("#recognize_initialized").text("");
            $("body").css("cursor", "auto");
          }
        }
      },
      {
        id: "cancel_recognize",
        text: "キャンセル",
        click: async function () {
          $(this).dialog("close");
        }
      },
    ],
    open: function () { dialogToCenter($(this)); },
    beforeClose: function () { return !dictionarySaving && !ccfoliaSaving; },
    close: function () { $("body").css("cursor", "auto"); }, // カーソルを元に戻す
    width: "500",
  });

  $("#progress").dialog({ // 認識進捗
    autoOpen: false,
    modal: true,
    title: "音声認識",
    buttons: [
      {
        text: "", // ボタン名は動的に変える
        id: "progress_button",
        click: async function () {
          $(this).dialog("close");
        }
      },
    ],
    beforeClose: function (event, ui) { // ダイアログを閉じるときの処理
      return cancelRecognize();
    },
    open: function () { dialogToCenter($(this)); },
    width: "680",
  });

  $("#whispermodel").change(function () { // エンジンを選択し直したら警告表示を更新
    updateRecognizeWarning();
    $("#recognize_tabs").tabs("refresh");
    dialogToCenter($("#recognize"));
  });

  $("#ccfolia_enabled").change(async function () {
    updateCcfoliaInputState();
    await saveCcfoliaSettings();
  });
  $("#ccfolia_recording_start, #ccfolia_log_file").change(saveCcfoliaSettings);
  $("#ccfolia_log_drop").on("dragover dragenter", function (event) {
    event.preventDefault();
    event.stopPropagation();
  });
  $("#ccfolia_log_drop").on("drop", async function (event) {
    event.preventDefault();
    event.stopPropagation();
    if (!$("#ccfolia_enabled").prop("checked")) {
      return;
    }
    const files = event.originalEvent.dataTransfer.files;
    if (files.length === 0) {
      return;
    }
    const filePath = window.api.getPathForFile(files[0]);
    if (typeof filePath === "string" && filePath.length > 0) {
      if (!isCcfoliaJsonFile(filePath)) {
        alert("ココフォリアログにはJSONファイルを指定してください。");
        return;
      }
      $("#ccfolia_log_file").val(filePath);
      await saveCcfoliaSettings();
    }
  });
});

function isCcfoliaJsonFile(filePath) {
  return /(?:^|[\\/])[^\\/]+\.json$/i.test(filePath.trim());
}

function getCcfoliaFormSettings() {
  return {
    enabled: $("#ccfolia_enabled").prop("checked") === true,
    recording_start: $("#ccfolia_recording_start").val() || "",
    ccfolia_log: $("#ccfolia_log_file").val() || "",
  };
}

function updateCcfoliaInputState(processing = false) {
  const enabled = $("#ccfolia_enabled").prop("checked") === true;
  $("#ccfolia_recording_start, #ccfolia_log_file").prop("disabled", processing || !enabled);
  $("#ccfolia_enabled").prop("disabled", processing);
}

function setCcfoliaControlsDisabled(processing) {
  updateCcfoliaInputState(processing);
}

async function saveCcfoliaSettings() {
  if (!currentProject) {
    return;
  }
  ccfoliaSaving = true;
  setCcfoliaControlsDisabled(true);
  try {
    const saved = await window.api.setCcfoliaSettings(projectid, getCcfoliaFormSettings());
    $("#ccfolia_recording_start").val(saved.recording_start
      ? saved.recording_start.replace(/\+09:00$/, "")
      : "");
    $("#ccfolia_log_file").val(saved.ccfolia_log);
    currentProject.recognize_options = {
      ...currentProject.recognize_options,
      ccfolia_enabled: saved.enabled,
      recording_start: saved.recording_start,
      ccfolia_log: saved.ccfolia_log,
    };
  } catch (err) {
    console.error(err);
    alert("ココフォリアログ設定を保存できませんでした。入力内容とログを確認してください。");
  } finally {
    ccfoliaSaving = false;
    setCcfoliaControlsDisabled(false);
  }
}

// ダイアログをウィンドウ中央に移動 （デフォルトだとスクロール込みのウィンドウサイズの中央に表示されてしまう）
function dialogToCenter($t) {
  //console.log(`ウィンドウの高さ: ${windowHeight}`);
  //const windowheight = $(window).height(); // これはスクロール込みの高さ

  const windowHeight = window.innerHeight || document.documentElement.clientHeight || document.body.clientHeight;
  $p = $t.parent();
  const height = $p.outerHeight(true);
  var top = $(window).scrollTop() + (windowHeight - height) / 2;
  $p.offset({ top: top });
}

// 音声認識エンジンキャンセル
function cancelRecognize() {
  if (rec_process_running) {
    if (confirm("音声認識を中断しますか？")) {
      $("#progress_button").text("中断待ち…").prop("disabled", true); // 二度押し防止
      window.api.cancelRecognize();
      rec_canceled = true;
    }
    return false; // ここではウィンドウを閉じず、プロセスが落ちてから閉じられるようにする
  }
  return true;
}


let rec_progress; // 音声認識の進捗 
let rec_process_running = false; // 音声認識エンジンの状況

/**
 * 起動時
 */
window.addEventListener('load', async (event) => {

  let config = await window.api.getConfig(); // コンフィグ取得
  console.log(config);
  if (config.whispermodel) {
    $("#whispermodel").val(config.whispermodel);
  }
  if (config.logowidth) {
    $("#logo").css("width", config.logowidth).css("height", "auto");
  }
  $("#logo").css("display", "block");
  $("#logo").resizable({ // ロゴの拡大縮小設定
    maxWidth: 704,
    minWidth: 100,
    aspectRatio: true,
    autoHide: true,
    stop: async function (event, ui) {
      let config = await window.api.getConfig();
      config.logowidth = $("#logo").css("width");
      await window.api.updateConfig(config); // サイズを保存
    }
  });
  $("#logo").parent().css("margin", "0px auto"); // ロゴを中央に

  reloadProjects(); // プロジェクト一覧描画

  /* callback登録 */
  window.api.on("engineStdout", engineStdout); // DisNOTEエンジンの標準出力を受け取る
  window.api.on("engineStderr", engineStderr); // DisNOTEエンジンのエラー出力を受け取る
  window.api.on("engineError", message => { engineErrorMessage = message; });
  window.api.on("engineClose", engineClose); // DisNOTEエンジンの終了コードを受け取る

  window.api.on("updateCuiProgress", updateCuiProgress); // CUIの進捗文字列表示
  window.api.on("checkedAudioFiles", checkedAudioFiles); // 音声ファイルの進捗テーブルの作成
  window.api.on("updateAudioFileProgress", updateAudioFileProgress); // 音声ファイルの進捗テーブルの更新
  window.api.on("updateLastProgress", updateLastProgress); // 最終処理の進捗テーブルの更新
  window.api.on("updateRecognitionDevice", updateRecognitionDevice); // 音声認識デバイスの表示更新
  window.api.on("rewriteProjectInfo", rewriteProjectInfo); // プロジェクトの情報を再表示


  document.querySelector('#disable_project').addEventListener('click', async (e) => { // プロジェクト無効化
    if (confirm("プロジェクトを削除しますか？\nもう一度同じファイルを登録すると復活します")) {
      await window.api.disableProject(projectid);
      alert("プロジェクトを削除しました");
      $("#recognize").dialog("close");
      await reloadProjects();
    }
  });
});

/**
 * 音声ファイルドロップ時
 */
document.addEventListener('drop', async (e) => {
  e.preventDefault();
  e.stopPropagation();

  let filePaths = [];

  for (const f of e.dataTransfer.files) { // e.dataTransfer.files のまま渡すとエラーになるのでpathだけの配列を作る
    const filePath = window.api.getPathForFile(f);
    console.log('File(s) you dragged here: ', filePath);
    if (typeof filePath === 'string' && filePath.length > 0) {
      filePaths.push(filePath);
    }
  }

  const newProjectId = await window.api.dropMediaFiles(filePaths); // 音声ファイルドロップ処理 → プロジェクト一覧再生成
  await reloadProjects();

  if (newProjectId != null) { // 新しくプロジェクトを追加した場合は認識ダイアログを開く
    openRecognizeDialog(newProjectId);
  }
});

/**
 * 認識ダイアログを開く
 * @param {認識するプロジェクトのID} id 
 */
let projectid;
let currentProject = null; // 認識ダイアログを開いているプロジェクトの情報
async function openRecognizeDialog(id) {
  let dictionaries;
  let ccfoliaSettings;
  try {
    dictionaries = await window.api.getDictionaries(id);
    ccfoliaSettings = await window.api.getCcfoliaSettings(id);
  } catch (err) {
    console.error(err);
    alert("認識設定を読み込めませんでした。ログを確認してください。");
    return;
  }
  projectid = id;
  currentProject = await window.api.getProject(id);
  $("#ccfolia_enabled").prop("checked", ccfoliaSettings.enabled);
  $("#ccfolia_recording_start").val(ccfoliaSettings.recording_start
    ? ccfoliaSettings.recording_start.replace(/\+09:00$/, "")
    : "");
  $("#ccfolia_log_file").val(ccfoliaSettings.ccfolia_log);
  updateCcfoliaInputState();
  const list = document.querySelector("#dictionary_list");
  list.replaceChildren();
  if (dictionaries.length === 0) {
    list.textContent = "dictフォルダにCSVファイルがありません。";
  }
  for (const dictionary of dictionaries) {
    const label = document.createElement("label");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = dictionary.enabled;
    checkbox.addEventListener("change", async () => {
      dictionarySaving = true;
      $("#dictionary_list input, #start_recognize, #cancel_recognize").prop("disabled", true);
      try {
        await window.api.setDictionaryEnabled(id, dictionary.name, checkbox.checked);
      } catch (err) {
        console.error(err);
        checkbox.checked = !checkbox.checked;
        alert("辞書設定を保存できませんでした。ログを確認してください。");
      } finally {
        dictionarySaving = false;
        $("#dictionary_list input, #start_recognize, #cancel_recognize").prop("disabled", false);
      }
    });
    label.append(checkbox, document.createTextNode(dictionary.name));
    const row = document.createElement("div");
    row.append(label);
    list.append(row);
  }
  $("#recognize").dialog("open");
  $("#start_recognize, #dictionary_list input").prop("disabled", false); // ボタンを復活させる
  $("#cancel_recognize").prop("disabled", false);// ボタンを復活させる          
  $("#recognize_initialized").text("　");
  updateRecognizeWarning();
  $("#recognize_tabs").tabs("refresh");
  dialogToCenter($("#recognize"));
}

/**
 * 認識済みプロジェクトに対して、バージョン未設定やエンジン変更を検知して警告を表示する
 */
function updateRecognizeWarning() {
  const warningTag = $("#recognize_warning");

  const isRecognized = currentProject && currentProject.recognized_time && currentProject.recognized_time !== "-";
  if (!isRecognized) {
    warningTag.hide();
    return;
  }

  if (!currentProject.recognized_version) { // バージョン未記録（v3以前の認識結果）
    warningTag.text("バージョン3以前で認識しています。認識結果がリセットされます").show();
    return;
  }

  const prevModel = currentProject.recognize_options && currentProject.recognize_options.whispermodel;
  if (prevModel && prevModel !== $("#whispermodel").val()) { // 前回認識時とエンジン（モデル）が異なる
    warningTag.text("エンジンを変更しました。認識結果がリセットされます").show();
    return;
  }

  warningTag.hide();
}

/**
 * プロジェクト一覧再描画
 */
async function reloadProjects() {
  let table = await window.api.getProjectsTable();
  document.querySelector('#projects').innerHTML = table;

  let config = await window.api.getConfig(); // コンフィグ取得
  $("#project_sort_key").val(config.project_sort_key); // ソート条件再生成
  $("#project_sort_order").text(config.project_sort_order == "desc" ? "↑" : "↓");

  document.querySelector('#project_sort_key').addEventListener('change', async (e) => { // ソート条件変更
    await window.api.updateProjectSortConfig($("#project_sort_key").val(), false);
    await reloadProjects();
  });
  document.querySelector('#project_sort_order').addEventListener('click', async (e) => { // 降順/照準変更
    await window.api.updateProjectSortConfig($("#project_sort_key").val(), true);
    await reloadProjects();
  });

  // プロジェクトごとの編集ボタンにイベントを追加
  const editbuttons = document.querySelectorAll("button.edit");
  for (const editbutton of editbuttons) {
    // console.log("projectid=" + editbutton.getAttribute("projectid"));
    editbutton.addEventListener('click', async (e) => {
      projectid = e.currentTarget.getAttribute("projectid"); // ボタンにはprojetid属性がついている
      window.api.editProject(projectid); // 編集開始
    });
  }

  // プロジェクトごとのrecognizeボタンにイベントを追加
  const recognizebuttons = document.querySelectorAll("button.recognize");
  for (const recognizebutton of recognizebuttons) {
    recognizebutton.addEventListener('click', async (e) => {
      openRecognizeDialog(e.currentTarget.getAttribute("projectid")); // ボタンにはprojetid属性がついている)
    });
  }

  // プロジェクトごとのfolderボタンにイベントを追加
  const folderbuttons = document.querySelectorAll("button.folder");
  for (const folderbutton of folderbuttons) {
    folderbutton.addEventListener('click', async (e) => {
      let projectid = e.currentTarget.getAttribute("projectid"); // ボタンにはprojetid属性がついている
      console.log("folderbutton click:" + projectid);
      await window.api.openProjectFolder(projectid);
    });
  }
}

document.addEventListener('dragover', (e) => {
  e.preventDefault();
  e.stopPropagation();
});

// CUIの進捗文字列表示
function updateCuiProgress(text) {
  document.querySelector('#progress_cui').innerText = text;

}

// 音声ファイルの進捗テーブルの作成
function checkedAudioFiles(tableHtml) {
  document.querySelector('#progress_table').innerHTML = tableHtml;

  $("#recognize").dialog("close"); // エンジン起動のダイアログを閉じる
  $("#progress_button").text("音声認識中断").prop("disabled", false); // ボタンを復活させる
  $("#progress").dialog("open"); // サイズがここで確定するのでダイアログを開く

  rec_canceled = false;

}


// 音声ファイルの進捗テーブルの更新
function updateAudioFileProgress(info) {
  const index = info.index;
  const stages = [
    { name: "setAudioFileInfo", start: 0, weight: 0, label: "準備中(1/4)" },
    { name: "seg", start: 0, weight: 80, label: "音声認識中(2/4)" },
    { name: "conv_audio", start: 80, weight: 20, label: "音声変換中(3/4)" },
    { name: "fihished", start: 100, weight: 0, label: "完了(4/4)" }
  ];
  const new_stage_id = stages.findIndex(stage => stage.name === info.stage);
  if (new_stage_id < 0) {
    console.error("不明な進捗ステージ:", info.stage);
    return;
  }
  const progress = info.max > 0 && Number.isFinite(Number(info.progress))
    ? Math.max(0, Math.min(1, info.progress / info.max))
    : 0;

  /**
   * rec_progressのフォーマット
   * rec_progress[index] = { // 音声ファイルごとの配列
   *    "progress" : { // ステージごとの進捗
   *       "seg" : 0.5
   *    },
   *    "stage" : "seg" // 現在のステージ
   * }
   */
  // 進捗度合いを保持（非同期で呼び出される。巻き戻らないようにする）
  if (!(index in rec_progress)) {
    rec_progress[index] = {};
    rec_progress[index]["progress"] = {};
  }
  // ステージが後であれば更新
  const current_stage_id = stages.findIndex(stage => stage.name === rec_progress[index]["stage"]);
  if (new_stage_id < current_stage_id) {
    return;
  }
  if (current_stage_id < new_stage_id) {
    rec_progress[index]["stage"] = info.stage;
  }

  // ステージ内の進捗も巻き戻らないようにする
  const stage_progress = rec_progress[index]["progress"];
  stage_progress[info.stage] = Math.max(stage_progress[info.stage] || 0, progress);
  const stage = stages[new_stage_id];
  const overall_progress = stage.start + stage.weight * stage_progress[info.stage];

  document.querySelector(`#stage_${index}`).innerHTML = stage.label;

  // 音声認識に全体の80%、音声変換に残りの20%を割り当てる
  document.querySelector(`#progress_main_${index}`).value = overall_progress;
  document.querySelector(`#percent_main_${index}`).innerText =
    overall_progress.toFixed(1) + "%";
  console.log(rec_progress);
}

/**
 * 最終処理の進捗を更新する
 */
function updateLastProgress(progress) {
  document.querySelector(`#progress_last`).value = progress;
  document.querySelector(`#percent_last`).innerText = progress.toFixed(1) + "%";
}

// 判定結果を進捗画面の「最終処理」の下に表示する
function updateRecognitionDevice(device) {
  const labels = { cuda: "CUDA版", cpu: "CPU版" };
  const deviceLabel = labels[device] || device;
  const element = document.querySelector("#recognition_device");
  if (element) {
    element.innerText = `音声認識デバイス: ${deviceLabel}`;
  }
}

/**
 * プロジェクトの情報を書き換えて画面に表示する
 */
function rewriteProjectInfo(project) {
  console.log(project);
  $(`#project_title_${project.id}`).text(project.title);
  $(`#project_times_${project.id} div.recognized`).prop("title", project.recognized_time);
  $(`#project_times_${project.id} div.recognized span`).text(project.recognized_time.substring(0, 10)); // 日付のところ(yyyy/MM/dd)だけ切り取る
  $(`#project_times_${project.id} div.modified`).prop("title", project.modified_time);
  $(`#project_times_${project.id} div.modified span`).text(project.modified_time.substring(0, 10)); // 日付のところ(yyyy/MM/dd)だけ切り取る
  $(`#project_times_${project.id} div.access`).prop("title", project.access_time);
  $(`#project_times_${project.id} div.access span`).text(project.access_time.substring(0, 10)); // 日付のところ(yyyy/MM/dd)だけ切り取る
  $(`#project_editbutton_${project.id}`).prop("disabled", (project.recognized_time.length > 10) ? false : true); // 編集ボタン
}
// DisNOTEエンジンの標準出力を受け取る
function engineStdout(logbody) {
  document.querySelector('#enginestdout').innerText = logbody; // TODO
  console.log(logbody);
}

// DisNOTEエンジンのエラー出力を受け取る
function engineStderr(outputLine) {
  //document.querySelector('#engineStderr').innerText = outputLine; // TODO
}

// DisNOTEエンジンの終了コードを受け取る
function engineClose(code) {
  console.log("engine exit code=" + code);
  $("#progress_button").text("閉じる").prop("disabled", false); // ただの閉じるボタンにする
  $("#start_recognize, #dictionary_list input").prop("disabled", false); // ボタンを復活させる
  setCcfoliaControlsDisabled(false);
  $("#cancel_recognize").prop("disabled", false);// ボタンを復活させる 
  $("body").css("cursor", "auto"); // カーソルを戻す

  if (engineErrorMessage && !rec_canceled) {
    alert(engineErrorMessage);
  } else if (code == 0) {
    if(rec_canceled){
      alert("音声認識を中断しました");
    }else{
      alert("正常に音声認識が完了しました");
    }
  } else if (code == null) {
    // キャンセル
  } else {
    alert("音声認識が上手くいきませんでした。ログファイル（logs\\disnote.log）を確認してください。\ncode=" + code);
  }
  rec_process_running = false; // とにかくプロセスは落ちた
}
