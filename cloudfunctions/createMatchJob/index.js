const cloud = require("wx-server-sdk");

cloud.init({
  env: cloud.DYNAMIC_CURRENT_ENV
});

const db = cloud.database();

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

  const jobResult = await db.collection("match_jobs").add({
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

  const jobId = jobResult._id;
  const assets = [
    assetFromFile("certification", files.certification, jobId, OPENID),
    assetFromFile("ledger", files.ledger, jobId, OPENID)
  ].filter(Boolean);

  await Promise.all(
    assets.map((asset) => db.collection("file_assets").add({ data: asset }))
  );

  return {
    ok: true,
    jobId
  };
};
