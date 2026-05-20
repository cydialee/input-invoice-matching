const cloud = require("wx-server-sdk");

cloud.init({
  env: cloud.DYNAMIC_CURRENT_ENV
});

const db = cloud.database();
const _ = db.command;

function isMissingCollection(error) {
  const message = `${error && (error.message || error.errMsg || "")}`;
  return message.includes("DATABASE_COLLECTION_NOT_EXIST") || message.includes("collection not exists");
}

exports.main = async (event) => {
  const { OPENID } = cloud.getWXContext();
  const { jobId, fileID, name, reportType } = event;
  if (!jobId || !fileID) {
    return { ok: false, error: "missing_job_or_file" };
  }

  let job;
  try {
    job = await db.collection("match_jobs").doc(jobId).get();
  } catch (error) {
    if (isMissingCollection(error)) {
      return {
        ok: false,
        code: "DATABASE_COLLECTION_NOT_EXIST",
        message: "缺少 match_jobs 集合，请先创建后台数据库集合。"
      };
    }
    throw error;
  }
  if (!job.data || job.data.ownerOpenid !== OPENID) {
    return { ok: false, error: "forbidden" };
  }

  try {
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
  } catch (error) {
    if (isMissingCollection(error)) {
      return {
        ok: false,
        code: "DATABASE_COLLECTION_NOT_EXIST",
        message: "缺少 file_assets 集合，请先创建后台数据库集合。"
      };
    }
    throw error;
  }

  await db.collection("match_jobs").doc(jobId).update({
    data: {
      reportFileIDs: _.push(fileID),
      updatedAt: db.serverDate()
    }
  });

  return { ok: true };
};
