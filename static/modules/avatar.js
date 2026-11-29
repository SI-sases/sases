export function resolveAvatar(role, senderName) {
  let url = "";
  try {
    url = role === "user"
      ? localStorage.getItem("sases_user_avatar") || ""
      : localStorage.getItem("sases_ai_avatar") || "";
    if (!url && senderName && window.__sasesSenderAvatars) {
      url = window.__sasesSenderAvatars[senderName] || "";
    }
  } catch (e) {}
  return url;
}

export function applyAvatar(el, role, senderName) {
  const url = resolveAvatar(role, senderName);
  if (url) {
    el.style.backgroundImage = "url('" + url + "')";
    el.style.backgroundSize = "cover";
    el.style.backgroundPosition = "center";
    el.style.backgroundRepeat = "no-repeat";
    el.textContent = "";
  }
}
