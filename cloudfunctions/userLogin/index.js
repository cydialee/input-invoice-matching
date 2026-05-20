const cloud = require("wx-server-sdk");

cloud.init({
  env: cloud.DYNAMIC_CURRENT_ENV
});

const db = cloud.database();

function isMissingCollection(error) {
  const message = `${error && (error.message || error.errMsg || "")}`;
  return message.includes("DATABASE_COLLECTION_NOT_EXIST") || message.includes("collection not exists");
}

exports.main = async (event) => {
  const { OPENID, APPID, UNIONID } = cloud.getWXContext();
  const profile = event.profile || {};
  const now = db.serverDate();
  const userDoc = {
    openid: OPENID,
    appid: APPID,
    unionid: UNIONID || null,
    nickName: profile.nickName || "微信用户",
    avatarUrl: profile.avatarUrl || "",
    lastLoginAt: now,
    updatedAt: now
  };

  try {
    await db.collection("users").doc(OPENID).set({
      data: {
        ...userDoc,
        createdAt: now
      }
    });
  } catch (error) {
    if (isMissingCollection(error)) {
      return {
        ok: false,
        code: "DATABASE_COLLECTION_NOT_EXIST",
        message: "缺少 users 集合，请在云开发数据库中先创建 users 集合。",
        requiredCollections: ["users", "match_jobs", "file_assets", "review_actions"]
      };
    }
    throw error;
  }

  return {
    ok: true,
    openid: OPENID,
    appid: APPID,
    unionid: UNIONID || null,
    user: userDoc
  };
};
