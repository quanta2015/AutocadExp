export function clone(e) {
  return JSON.parse(JSON.stringify(e));
}

export const formatDt = (d, t) => {
  d = d.replaceAll("-", "");
  t = t.replaceAll(":", "");
  return parseInt(`${d}${t}`);
};

export const decodeDt = (d) => {
  let date = d.toString();
  date = date.length > 12 ? date.substr(0, 12) : date;
  date = `${date.substr(2, 2)}-${date.substr(4, 2)}-${date.substr(6, 2)} ${date.substr(8, 2)}:${date.substr(10, 2)}`;
  return date;
};

export const max = (arr) => {
  if (arr.length === 0) {
    return null;
  }
  return Math.max(...arr);
};

export const isN = (e) => {
  return e === null || e === "" || e === undefined ? true : false;
};

export const isMobile = () => {
  return document.querySelector("html").clientWidth < 1000;
};

export const fix = (str, acc = 1) => {
  const num = parseFloat(str);
  if (isNaN(num)) {
    return "";
  }
  const ret = parseFloat(num.toFixed(acc));
  return ret;
};

export const msg = (info) => {
  notification.info({
    message: "提示",
    description: info,
    placement: "topLeft",
    style: {
      width: 300,
      color: "#ff0000",
      background: "rgba(255,255,255,.9)"
    }
  });
};
