const cloud = require("wx-server-sdk");

cloud.init({
  env: cloud.DYNAMIC_CURRENT_ENV
});

const db = cloud.database();

function isMissingCollection(error) {
  const message = `${error && (error.message || error.errMsg || "")}`;
  return message.includes("DATABASE_COLLECTION_NOT_EXIST") || message.includes("collection not exists");
}

function assetFromFile(kind, file, jobId, openid) {
  if (!file || !file.fileID) return null;
  return {
    jobId,
    ownerOpenid: openid,
    kind,
    fileID: file.fileID,
    name: file.name || "",
    storageRole: kind === "certification" || kind === "ledger" ? "upload" : "generated",
    createdAt: db.serverDate()
  };
}

exports.main = async (event) => {
  const { OPENID } = cloud.getWXContext();
  const now = db.serverDate();
  const summary = event.summary || {};
  const files = event.files || {};

  let jobResult;
  try {
    jobResult = await db.collection("match_jobs").add({
      data: {
        ownerOpenid: OPENID,
        period: event.period || "",
        status: "matched",
        files,
        summary,
        downloadUrl: event.downloadUrl || "",
        reviewRequired: Number(summary.review_count || 0),
        unmatchedCount: Number(summary.unmatched_count || 0),
        createdAt: now,
        updatedAt: now
      }
    });
  } catch (error) {
    if (isMissingCollection(error)) {
      return {
        ok: false,
        code: "DATABASE_COLLECTION_NOT_EXIST",
        message: "缺少 match_jobs 集合，请先在云开发数据库创建 match_jobs、file_assets。",
        requiredCollections: ["users", "match_jobs", "file_assets", "review_actions"]
      };
    }
    throw error;
  }

  const jobId = jobResult._id;
  const assets = [
    assetFromFile("certification", files.certification, jobId, OPENID),
    assetFromFile("ledger", files.ledger, jobId, OPENID)
  ].filter(Boolean);

  try {
    await Promise.all(
      assets.map((asset) => db.collection("file_assets").add({ data: asset }))
    );
  } catch (error) {
    if (isMissingCollection(error)) {
      return {
        ok: false,
        code: "DATABASE_COLLECTION_NOT_EXIST",
        message: "缺少 file_assets 集合，请先在云开发数据库创建 file_assets。",
        jobId,
        requiredCollections: ["users", "match_jobs", "file_assets", "review_actions"]
      };
    }
    throw error;
  }

  return {
    ok: true,
    jobId
  };
};
