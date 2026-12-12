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

export function resolveAvatarUrl(role, senderName, explicitUrl) {
  if (explicitUrl) return explicitUrl;
  return resolveAvatar(role, senderName);
}

export function applyAvatar(el, role, senderName, explicitUrl) {
  const url = resolveAvatarUrl(role, senderName, explicitUrl);
  if (url) {
    el.style.backgroundColor = '#f2f3f5';
    el.style.backgroundImage = "url('" + url + "')";
    el.style.backgroundSize = "cover";
    el.style.backgroundPosition = "center";
    el.style.backgroundRepeat = "no-repeat";
    el.textContent = "";
  }
}
