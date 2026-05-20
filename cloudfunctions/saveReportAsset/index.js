const cloud = require("wx-server-sdk");

cloud.init({
  env: cloud.DYNAMIC_CURRENT_ENV
});

const db = cloud.database();
const _ = db.command;

exports.main = async (event) => {
  const { OPENID } = cloud.getWXContext();
  const { jobId, fileID, name, reportType } = event;
  if (!jobId || !fileID) {
    return { ok: false, error: "missing_job_or_file" };
  }

  const job = await db.collection("match_jobs").doc(jobId).get();
  if (!job.data || job.data.ownerOpenid !== OPENID) {
    return { ok: false, error: "forbidden" };
  }

  await db.collection("file_assets").add({
    data: {
      jobId,
      ownerOpenid: OPENID,
      kind: reportType || "match_report",
      storageRole: "generated",
      fileID,
      name: name || "match-report.xlsx",
      createdAt: db.serverDate()
    }
  });

  await db.collection("match_jobs").doc(jobId).update({
    data: {
      reportFileIDs: _.push(fileID),
      updatedAt: db.serverDate()
    }
  });

  return { ok: true };
};
