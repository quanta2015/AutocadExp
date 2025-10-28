const mode = import.meta.env.MODE;

var API_SERVER = "http://localhost:3000";

if (mode === "development") {
  // API_SERVER = "http://121.40.124.170";
  API_SERVER = "http://localhost:3000";
}

if (mode === "production") {
  // API_SERVER = "http://121.40.124.170";
  // API_SERVER = "http://47.114.124.209";
}

export { API_SERVER };
