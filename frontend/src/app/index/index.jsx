// import React, { useState, useEffect, useMemo } from "react";
// import { Form, Input, Button, Spin, message, Upload, Space } from "antd";
// import styles from "./index.module.less";
// import { PlusOutlined, UploadOutlined, CloseOutlined } from "@ant-design/icons";
// import { get, post } from "@/util/request";
// import * as urls from "@/constant/urls";
// import { API_SERVER } from "@/constant/apis";

// import Canvas from "./canvas";

// const toUrl = (item) => {
//   return `${API_SERVER}/converted/${item.id}/${item.png_path}`;
// };

// const Run = () => {
//   const [loading, setLoading] = useState(false);
//   const [data, setData] = useState([]);
//   const [show, setShow] = useState(false);
//   const [result, setResult] = useState(false);

//   const [id, setId] = useState(null);
//   const [projectName, setProjectName] = useState("");
//   const [pdfFile, setPdfFile] = useState(null);
//   const [uploading, setUploading] = useState(false);
//   const [progress, setProgress] = useState(0);
//   const [currentStatus, setCurrentStatus] = useState("idle");

//   const fetchProjectList = async () => {
//     try {
//       setLoading(true);
//       const response = await get(urls.API_PROJECT_LIST);
//       setData(response.data || []);
//       message.success("获取工程列表成功");
//     } catch (error) {
//       message.error("获取工程列表失败");
//     } finally {
//       setLoading(false);
//     }
//   };

//   useEffect(() => {
//     fetchProjectList();
//   }, []);

//   const handleFileChange = (info) => {
//     const file = info.fileList[0]?.originFileObj;

//     console.log(file, "debug");
//     if (!file) {
//       setPdfFile(null);
//       return;
//     }
//     if (file.type !== "application/pdf") {
//       message.error("请选择PDF文件");
//       return;
//     }
//     if (file.size > 50 * 1024 * 1024) {
//       message.error("文件大小不能超过50MB");
//       return;
//     }
//     setPdfFile(file);
//     setProjectName(`xxx-${file.name.replace(".pdf", "")}`);
//   };

//   const createProject = async () => {
//     if (!projectName.trim()) {
//       message.error("请输入工程名称");
//       return;
//     }
//     if (!pdfFile) {
//       message.error("请选择PDF文件");
//       return;
//     }

//     setUploading(true);
//     setCurrentStatus("uploading");
//     setProgress(0);

//     try {
//       const formData = new FormData();
//       formData.append("name", projectName.trim());
//       formData.append("pdf", pdfFile);

//       const r = await post(urls.API_PROJECT_LIST, formData, {
//         headers: { "Content-Type": "multipart/form-data" },
//         timeout: 600000,
//         onUploadProgress: (progressEvent) => {
//           const percent = Math.round((progressEvent.loaded * 100) / progressEvent.total);
//           setProgress(percent);
//         }
//       });

//       message.success(`处理完成！共 ${r.detections.length} 个目标`);
//       await fetchProjectList();
//       // 重置表单状态
//       setProjectName("");
//       setPdfFile(null);
//       setCurrentStatus("idle");

//       // 最后关闭弹窗
//       setShow(false);
//     } catch (error) {
//       console.error("创建工程失败:", error);
//       message.error(`创建失败: ${error?.message || "服务器内部错误"}`);
//     } finally {
//       setUploading(false);
//     }
//   };

//   const showResult = (item) => {
//     setId(item.id);
//     setResult(true);
//   };

//   return (
//     <Spin spinning={loading}>
//       <div className={styles.index}>
//         <div className={styles.fun}>
//           <Button type="primary" icon={<PlusOutlined />} className="input-btn" onClick={() => setShow(true)}>
//             添加工程
//           </Button>
//         </div>
//         <div className={styles.list}>
//           {data.map((item) => (
//             <div key={item.id} className={styles.item} onClick={() => showResult(item)}>
//               <div className={styles.name}>{item.name}</div>
//               <img className={styles.img} src={toUrl(item)} alt={item.name} />

//               <div className={styles.info}>
//                 <div className={styles.id}>ID: {item.id}</div>
//                 <div className={styles.status}>状态: {item.status}</div>
//                 <div>
//                   零件数量: <i className={styles.count}>{item.detection_count}</i>
//                 </div>
//                 <div className={styles.time}>创建时间: {item.created_at}</div>
//               </div>
//             </div>
//           ))}
//         </div>
//       </div>

//       {show && (
//         <div className={styles.add}>
//           <div className={styles.warp}>
//             <div className={styles.row}>
//               <label style={{ display: "block", marginBottom: 8, fontWeight: "bold" }}>工程名称 *</label>
//               <Input
//                 value={projectName}
//                 onChange={(e) => setProjectName(e.target.value)}
//                 placeholder="请输入工程名称"
//                 size="large"
//                 disabled={uploading}
//               />
//             </div>

//             <div className={styles.row}>
//               <label style={{ display: "block", marginBottom: 8, fontWeight: "bold" }}>选择PDF文件 *</label>
//               <Upload
//                 accept=".pdf"
//                 beforeUpload={() => false}
//                 fileList={
//                   pdfFile
//                     ? [
//                         {
//                           uid: "1",
//                           name: pdfFile.name,
//                           status: "done"
//                         }
//                       ]
//                     : []
//                 }
//                 onChange={handleFileChange}
//                 maxCount={1}
//                 disabled={uploading}
//               >
//                 <Button icon={<UploadOutlined />} disabled={uploading}>
//                   选择PDF文件
//                 </Button>
//               </Upload>
//               <div style={{ fontSize: 12, color: "#666", marginTop: 4 }}>支持PDF格式，最大50MB</div>
//             </div>

//             {currentStatus === "uploading" && (
//               <div className={styles.row}>
//                 <div
//                   style={{
//                     display: "flex",
//                     justifyContent: "space-between",
//                     alignItems: "center",
//                     marginBottom: 8
//                   }}
//                 >
//                   <span>上传进度</span>
//                   <span>{progress}%</span>
//                 </div>
//               </div>
//             )}

//             <div className={styles.fun}>
//               <Button
//                 type="primary"
//                 icon={<PlusOutlined />}
//                 onClick={createProject}
//                 loading={uploading}
//                 disabled={!projectName.trim() || !pdfFile || uploading}
//                 size="large"
//                 block
//                 className={styles.button}
//               >
//                 {uploading ? "处理中..." : "创建工程"}
//               </Button>
//               <Button
//                 type="primary"
//                 style={{ width: 100 }}
//                 onClick={() => setShow(false)}
//                 disabled={uploading}
//                 size="large"
//                 danger
//                 className={styles.button}
//               >
//                 取消
//               </Button>
//             </div>
//           </div>
//         </div>
//       )}

//       {result && <Canvas id={id} close={() => setResult(false)} />}
//     </Spin>
//   );
// };

// export default Run;

import React, { useState, useEffect, useMemo } from "react";
import { Form, Input, Button, Spin, message, Upload, Space, Pagination } from "antd"; // ← 新增 Pagination
import styles from "./index.module.less";
import { PlusOutlined, UploadOutlined, CloseOutlined } from "@ant-design/icons";
import { get, post } from "@/util/request";
import * as urls from "@/constant/urls";
import { API_SERVER } from "@/constant/apis";

import Canvas from "./canvas";

const toUrl = (item) => `${API_SERVER}/converted/${item.id}/${item.png_path}`;

const Run = () => {
  const [loading, setLoading] = useState(false);
  const [data, setData] = useState([]);
  const [show, setShow] = useState(false);
  const [result, setResult] = useState(false);

  const [id, setId] = useState(null);
  const [projectName, setProjectName] = useState("");
  const [pdfFile, setPdfFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [currentStatus, setCurrentStatus] = useState("idle");

  // —— 新增：分页状态 —— //
  const [current, setCurrent] = useState(1);
  const [pageSize, setPageSize] = useState(15);

  const fetchProjectList = async () => {
    try {
      setLoading(true);
      const response = await get(urls.API_PROJECT_LIST);
      const list = response.data || [];
      setData(list);
      setCurrent(1); // ← 新增：数据变化后回到第 1 页，防止越界
      message.success("获取工程列表成功");
    } catch (error) {
      message.error("获取工程列表失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchProjectList();
  }, []);

  const handleFileChange = (info) => {
    const file = info.fileList[0]?.originFileObj;
    if (!file) {
      setPdfFile(null);
      return;
    }
    if (file.type !== "application/pdf") {
      message.error("请选择PDF文件");
      return;
    }
    if (file.size > 50 * 1024 * 1024) {
      message.error("文件大小不能超过50MB");
      return;
    }
    setPdfFile(file);
    setProjectName(`xxx-${file.name.replace(".pdf", "")}`);
  };

  const createProject = async () => {
    if (!projectName.trim()) {
      message.error("请输入工程名称");
      return;
    }
    if (!pdfFile) {
      message.error("请选择PDF文件");
      return;
    }

    setUploading(true);
    setCurrentStatus("uploading");
    setProgress(0);

    try {
      const formData = new FormData();
      formData.append("name", projectName.trim());
      formData.append("pdf", pdfFile);

      const r = await post(urls.API_PROJECT_LIST, formData, {
        headers: { "Content-Type": "multipart/form-data" },
        timeout: 600000,
        onUploadProgress: (pe) => {
          const percent = Math.round((pe.loaded * 100) / pe.total);
          setProgress(percent);
        }
      });

      message.success(`处理完成！共 ${r.detections.length} 个目标`);
      await fetchProjectList();
      setProjectName("");
      setPdfFile(null);
      setCurrentStatus("idle");
      setShow(false);
    } catch (error) {
      console.error("创建工程失败:", error);
      message.error(`创建失败: ${error?.message || "服务器内部错误"}`);
    } finally {
      setUploading(false);
    }
  };

  const showResult = (item) => {
    setId(item.id);
    setResult(true);
  };

  // —— 新增：当前页数据 —— //
  const pagedData = useMemo(() => {
    const start = (current - 1) * pageSize;
    const end = start + pageSize;
    return data.slice(start, end);
  }, [data, current, pageSize]);

  return (
    <Spin spinning={loading}>
      <div className={styles.index}>
        <div className={styles.fun}>
          <Button type="primary" icon={<PlusOutlined />} className="input-btn" onClick={() => setShow(true)}>
            添加工程
          </Button>
        </div>

        <div className={styles.list}>
          {pagedData.map((item) => (
            <div key={item.id} className={styles.item} onClick={() => showResult(item)}>
              <div className={styles.name}>{item.name}</div>
              <img className={styles.img} src={toUrl(item)} alt={item.name} />
              <div className={styles.info}>
                <div className={styles.id}>ID: {item.id}</div>
                <div className={styles.status}>状态: {item.status}</div>
                <div>
                  零件数量: <i className={styles.count}>{item.detection_count}</i>
                </div>
                <div className={styles.time}>创建时间: {item.created_at}</div>
              </div>
            </div>
          ))}
        </div>

        {/* —— 新增：分页条 —— */}
        <div style={{ display: "flex", justifyContent: "center", marginTop: 16 }}>
          <Pagination
            current={current}
            pageSize={pageSize}
            total={data.length}
            onChange={(page, size) => {
              if (size !== pageSize) {
                setPageSize(size);
                setCurrent(1); // 切换每页条数时回到第一页
              } else {
                setCurrent(page);
              }
            }}
            showTotal={(total, range) => `${range[0]}-${range[1]} / 共 ${total} 个工程`}
          />
        </div>
      </div>

      {show && (
        <div className={styles.add}>
          <div className={styles.warp}>
            <div className={styles.row}>
              <label style={{ display: "block", marginBottom: 8, fontWeight: "bold" }}>工程名称 *</label>
              <Input
                value={projectName}
                onChange={(e) => setProjectName(e.target.value)}
                placeholder="请输入工程名称"
                size="large"
                disabled={uploading}
              />
            </div>

            <div className={styles.row}>
              <label style={{ display: "block", marginBottom: 8, fontWeight: "bold" }}>选择PDF文件 *</label>
              <Upload
                accept=".pdf"
                beforeUpload={() => false}
                fileList={
                  pdfFile
                    ? [
                        {
                          uid: "1",
                          name: pdfFile.name,
                          status: "done"
                        }
                      ]
                    : []
                }
                onChange={handleFileChange}
                maxCount={1}
                disabled={uploading}
              >
                <Button icon={<UploadOutlined />} disabled={uploading}>
                  选择PDF文件
                </Button>
              </Upload>
              <div style={{ fontSize: 12, color: "#666", marginTop: 4 }}>支持PDF格式，最大50MB</div>
            </div>

            {currentStatus === "uploading" && (
              <div className={styles.row}>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    marginBottom: 8
                  }}
                >
                  <span>上传进度</span>
                  <span>{progress}%</span>
                </div>
              </div>
            )}

            <div className={styles.fun}>
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={createProject}
                loading={uploading}
                disabled={!projectName.trim() || !pdfFile || uploading}
                size="large"
                block
                className={styles.button}
              >
                {uploading ? "处理中..." : "创建工程"}
              </Button>
              <Button
                type="primary"
                style={{ width: 100 }}
                onClick={() => setShow(false)}
                disabled={uploading}
                size="large"
                danger
                className={styles.button}
              >
                取消
              </Button>
            </div>
          </div>
        </div>
      )}

      {result && <Canvas id={id} close={() => setResult(false)} />}
    </Spin>
  );
};

export default Run;
