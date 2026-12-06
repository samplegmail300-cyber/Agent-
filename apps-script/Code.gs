// Daily YouTube uploader. Runs inside YOUR Google account (no token expiry).
// Reads the newest video from the GitHub release and uploads it to YouTube.

var REPO = "samplegmail300-cyber/Agent-";
var PRIVACY = "private"; // change to "public" when you are happy with the videos
var BASE = "https://github.com/" + REPO + "/releases/download/latest/";

function checkAndUpload() {
  var props = PropertiesService.getScriptProperties();
  var metaRes = UrlFetchApp.fetch(BASE + "meta.json", {muteHttpExceptions: true, followRedirects: true});
  if (metaRes.getResponseCode() !== 200) {
    Logger.log("No release yet: " + metaRes.getResponseCode());
    return;
  }
  var meta = JSON.parse(metaRes.getContentText());
  if (props.getProperty("lastId") === meta.id) {
    Logger.log("Nothing new.");
    return;
  }
  var blob = UrlFetchApp.fetch(BASE + "video.mp4", {followRedirects: true}).getBlob().setName("video.mp4");
  var resource = {
    snippet: {title: meta.title, description: meta.description, tags: meta.tags, categoryId: "27"},
    status: {privacyStatus: PRIVACY, selfDeclaredMadeForKids: false}
  };
  var video = YouTube.Videos.insert(resource, "snippet,status", blob);
  props.setProperty("lastId", meta.id);
  Logger.log("Uploaded: https://youtube.com/watch?v=" + video.id);
}

// Run this ONCE: it creates the hourly trigger.
function setup() {
  ScriptApp.getProjectTriggers().forEach(function (t) { ScriptApp.deleteTrigger(t); });
  ScriptApp.newTrigger("checkAndUpload").timeBased().everyHours(1).create();
  Logger.log("Trigger created.");
}
