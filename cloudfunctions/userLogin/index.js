const cloud = require("wx-server-sdk");

cloud.init({
  env: cloud.DYNAMIC_CURRENT_ENV
});

const db = cloud.database();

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

  await db.collection("users").doc(OPENID).set({
    data: {
      ...userDoc,
      createdAt: now
    }
  });

  return {
    ok: true,
    openid: OPENID,
    appid: APPID,
    unionid: UNIONID || null,
    user: userDoc
  };
};
