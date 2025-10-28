// // components/AnnotationCanvas.js
// import React, { useRef, useEffect, useState, useMemo } from "react";
// import { Card, List, Tag, Space, Slider, Select, Button, message, Checkbox } from "antd";
// import {
//   EyeOutlined,
//   SettingOutlined,
//   ArrowLeftOutlined,
//   ZoomInOutlined,
//   ZoomOutOutlined,
//   RedoOutlined
// } from "@ant-design/icons";
// import styles from "./result.module.less";
// import { get } from "@/util/request";
// import { API_SERVER } from "@/constant/apis";
// import * as urls from "@/constant/urls";
// import { LABEL } from "@/constant/data";

// const MIN_SCALE = 0.2;
// const MAX_SCALE = 5;

// const toUrl = (o) => `${API_SERVER}/converted/${o.id}/${o.png_path}`;

// const AnnotationCanvas = ({ id, close }) => {
//   const canvasRef = useRef(null);
//   const containerRef = useRef(null);

//   // UI 相关的可见状态（用于控件与显示）
//   const [scale, setScale] = useState(1);
//   const [offset, setOffset] = useState({ x: 0, y: 0 });
//   const [dragging, setDragging] = useState(false);

//   const [selectedClass, setSelectedClass] = useState("全部");
//   const [confidenceThreshold, setConfidenceThreshold] = useState(0.9);
//   const [imgNatural, setImgNatural] = useState({ w: 0, h: 0 }); // 仍保留给 UI
//   const imgNaturalRef = useRef({ w: 0, h: 0 });

//   const [loading, setLoading] = useState(false);
//   const [detections, setDetections] = useState([]);
//   const [imageUrl, setImageUrl] = useState("");
//   const [showPrec, setShowPrec] = useState(false);
//   const showPrecRef = useRef(true);

//   // 拖拽起点
//   const dragStartRef = useRef({ x: 0, y: 0 });

//   // 高频绘制所用的 ref（不触发 React 渲染）
//   const imgRef = useRef(null);
//   const scaleRef = useRef(1);
//   const offsetRef = useRef({ x: 0, y: 0 });
//   const detsRef = useRef([]);
//   const animRef = useRef(0);

//   /** rAF 调度，避免每次事件都完整绘制一遍 */
//   const scheduleDraw = () => {
//     if (animRef.current) cancelAnimationFrame(animRef.current);
//     animRef.current = requestAnimationFrame(() => {
//       animRef.current = 0;
//       draw();
//     });
//   };

//   const ensureCanvasPixelSize = () => {
//     const container = containerRef.current;
//     const canvas = canvasRef.current;
//     if (!container || !canvas) return;
//     const rect = container.getBoundingClientRect();
//     const nextW = Math.max(100, Math.floor(rect.width));
//     const nextH = Math.max(200, Math.floor(rect.height));
//     if (canvas.width !== nextW) canvas.width = nextW;
//     if (canvas.height !== nextH) canvas.height = nextH;
//   };

//   /** 真正的绘制函数：不再 new Image，不再 setState */
//   const draw = () => {
//     const canvas = canvasRef.current;
//     const img = imgRef.current;
//     // if (!canvas || !img || !imgNatural.w || !imgNatural.h) return;
//     const { w: natW, h: natH } = imgNaturalRef.current;
//     if (!canvas || !img || !natW || !natH) return;

//     const ctx = canvas.getContext("2d");
//     const { width, height } = canvas;

//     ctx.clearRect(0, 0, width, height);

//     const s = scaleRef.current;
//     const { x: ox, y: oy } = offsetRef.current;
//     const drawW = natW * s;
//     const drawH = natH * s;

//     ctx.drawImage(img, ox, oy, drawW, drawH);

//     // 画框
//     for (const det of detsRef.current) {
//       const { x1, y1, x2, y2, score, cls } = det;

//       const sx1 = x1 * s + ox;
//       const sy1 = y1 * s + oy;
//       const sx2 = x2 * s + ox;
//       const sy2 = y2 * s + oy;

//       const color = `rgb(180,0,0)`;
//       ctx.beginPath();
//       ctx.rect(sx1, sy1, sx2 - sx1, sy2 - sy1);
//       ctx.lineWidth = 2;
//       ctx.strokeStyle = color;
//       ctx.stroke();

//       ctx.fillStyle = "rgba(180,0,0,0.12)";
//       ctx.fill();

//       // const label = showPrec ? `${LABEL[cls]} ${(score * 100).toFixed(1)}%` : LABEL[cls];
//       const label = showPrecRef.current ? `${LABEL[cls]} ${(score * 100).toFixed(1)}%` : LABEL[cls];
//       ctx.font = "12px Arial";
//       const tw = ctx.measureText(label).width + 8;
//       const th = 18;
//       ctx.fillStyle = color;
//       ctx.fillRect(sx1, sy1 - th, tw, th);
//       ctx.fillStyle = "#fff";
//       ctx.fillText(label, sx1 + 4, sy1 - 5);
//     }
//   };

//   /** 获取项目数据 */
//   const fetchProject = async () => {
//     try {
//       setLoading(true);
//       const r = await get(`${urls.API_PROJECT}?id=${id}`);

//       setImageUrl(toUrl(r) || "");
//       // 你的后端把检测数据放在 r.data，这里按你的代码保持一致
//       const dets = r.data || [];
//       setDetections(Array.isArray(dets) ? dets : []);

//       message.success("获取工程成功");
//     } catch (error) {
//       console.error("获取工程失败:", error);
//       message.error("获取工程失败");
//     } finally {
//       setLoading(false);
//     }
//   };

//   useEffect(() => {
//     fetchProject();
//     // eslint-disable-next-line react-hooks/exhaustive-deps
//   }, []);

//   useEffect(() => {
//     showPrecRef.current = showPrec;
//     scheduleDraw();
//   }, [showPrec]);

//   /** 类别列表 */
//   const classes = useMemo(() => {
//     const uniqueClasses = Array.from(new Set(detections.map((d) => d.cls)));
//     return ["全部", ...uniqueClasses];
//   }, [detections]);

//   /** 过滤后的检测目标 */
//   const filteredDetections = useMemo(() => {
//     return detections.filter(
//       (det) => (selectedClass === "全部" || det.cls === selectedClass) && det.score >= confidenceThreshold
//     );
//   }, [detections, selectedClass, confidenceThreshold]);

//   /** 图片只加载一次，完成后计算初始缩放/偏移，并写入 ref 与 state */
//   useEffect(() => {
//     if (!imageUrl) return;

//     const img = new Image();
//     img.crossOrigin = "anonymous"; // 若跨域图片需要
//     img.onload = () => {
//       imgRef.current = img;
//       imgNaturalRef.current = { w: img.width, h: img.height };
//       setImgNatural({ w: img.width, h: img.height }); // 仅用于 UI 显示

//       const container = containerRef.current;
//       if (container) {
//         const rect = container.getBoundingClientRect();
//         const cw = rect.width;
//         const ch = rect.height;
//         const scaleX = cw / img.width;
//         const scaleY = ch / img.height;
//         const initScale = Math.min(scaleX, scaleY, 1);

//         const scaledW = img.width * initScale;
//         const scaledH = img.height * initScale;
//         const initOffsetX = (cw - scaledW) / 2;
//         const initOffsetY = (ch - scaledH) / 2;

//         // 同步到 state（控件显示）与 ref（高频绘制）
//         setScale(initScale);
//         setOffset({ x: initOffsetX, y: initOffsetY });
//         scaleRef.current = initScale;
//         offsetRef.current = { x: initOffsetX, y: initOffsetY };
//       }
//       // 确保有像素尺寸后，直接绘制首帧，避免依赖异步 state
//       ensureCanvasPixelSize();
//       draw();
//     };
//     img.src = imageUrl;
//   }, [imageUrl]);

//   /** filteredDetections 变化时同步到 ref 并重绘 */
//   useEffect(() => {
//     detsRef.current = filteredDetections;
//     scheduleDraw();
//   }, [filteredDetections]);

//   // 仅初始化一次，避免首次宽高为 0
//   useEffect(() => {
//     const container = containerRef.current;
//     const canvas = canvasRef.current;
//     if (!container || !canvas) return;
//     const rect = container.getBoundingClientRect();
//     canvas.width = Math.max(100, Math.floor(rect.width));
//     canvas.height = Math.max(200, Math.floor(rect.height));
//   }, []);

//   /** 鼠标拖拽：高频更新 ref，rAF 绘制；抬起时同步回 state */
//   const onMouseDown = (e) => {
//     if (e.button !== 0) return;
//     setDragging(true);
//     dragStartRef.current = {
//       x: e.clientX - offsetRef.current.x,
//       y: e.clientY - offsetRef.current.y
//     };
//     window.addEventListener("mousemove", onMouseMove);
//     window.addEventListener("mouseup", onMouseUp);
//   };

//   const onMouseMove = (e) => {
//     offsetRef.current = {
//       x: e.clientX - dragStartRef.current.x,
//       y: e.clientY - dragStartRef.current.y
//     };
//     scheduleDraw();
//   };

//   const onMouseUp = () => {
//     setDragging(false);
//     setOffset(offsetRef.current); // 同步状态用于 UI 显示
//     window.removeEventListener("mousemove", onMouseMove);
//     window.removeEventListener("mouseup", onMouseUp);
//   };

//   /** 滚轮缩放：更新 ref + rAF 绘制；同步到 state（可按需节流） */
//   useEffect(() => {
//     const cont = containerRef.current;
//     if (!cont) return;

//     const onWheel = (e) => {
//       if (!canvasRef.current) return;
//       e.preventDefault();

//       const rect = cont.getBoundingClientRect();
//       const mx = e.clientX - rect.left;
//       const my = e.clientY - rect.top;

//       const dir = e.deltaY < 0 ? 1 : -1;
//       const zoom = 1 + dir * 0.12;

//       const currScale = scaleRef.current;
//       const newScaleRaw = currScale * zoom;
//       const newScale = Math.max(MIN_SCALE, Math.min(MAX_SCALE, newScaleRaw));
//       if (newScale === currScale) return;

//       const { x: ox, y: oy } = offsetRef.current;
//       const nx = mx - ((mx - ox) / currScale) * newScale;
//       const ny = my - ((my - oy) / currScale) * newScale;

//       // 更新 ref
//       scaleRef.current = newScale;
//       offsetRef.current = { x: nx, y: ny };

//       // 取消可能挂起的 rAF，立即同步绘制，确保“立刻刷新”
//       if (animRef.current) {
//         cancelAnimationFrame(animRef.current);
//         animRef.current = 0;
//       }
//       draw(); // 👈 关键：直接画，不等下一帧

//       // 轻量同步 UI（不需要每个滚轮事件都 set，多数场景这样已足够及时）
//       setScale(newScale);
//       setOffset({ x: nx, y: ny });
//     };

//     cont.addEventListener("wheel", onWheel, { passive: false });
//     return () => cont.removeEventListener("wheel", onWheel);
//   }, []);

//   /** 保持中心缩放：同时更新 ref 与 state，再绘制 */
//   const setScaleKeepCenter = (newScale) => {
//     const cont = containerRef.current;
//     if (!cont) {
//       scaleRef.current = newScale;
//       setScale(newScale);
//       scheduleDraw();
//       return;
//     }
//     const rect = cont.getBoundingClientRect();
//     const cx = rect.width / 2;
//     const cy = rect.height / 2;

//     const currScale = scaleRef.current;
//     const { x: ox, y: oy } = offsetRef.current;

//     const nx = cx - ((cx - ox) / currScale) * newScale;
//     const ny = cy - ((cy - oy) / currScale) * newScale;

//     scaleRef.current = newScale;
//     offsetRef.current = { x: nx, y: ny };

//     setScale(newScale);
//     setOffset({ x: nx, y: ny });

//     scheduleDraw();
//   };

//   /** 点击列表项，平移框到中心 */
//   const handleDetectionClick = (det) => {
//     const cont = containerRef.current;
//     if (!cont) return;

//     const cx = cont.clientWidth / 2;
//     const cy = cont.clientHeight / 2;

//     const s = scaleRef.current;
//     const { x: ox, y: oy } = offsetRef.current;

//     const sx1 = det.x1 * s + ox;
//     const sy1 = det.y1 * s + oy;
//     const sx2 = det.x2 * s + ox;
//     const sy2 = det.y2 * s + oy;

//     const bx = (sx1 + sx2) / 2;
//     const by = (sy1 + sy2) / 2;

//     const nx = ox + (cx - bx);
//     const ny = oy + (cy - by);

//     offsetRef.current = { x: nx, y: ny };
//     setOffset({ x: nx, y: ny });
//     scheduleDraw();
//   };

//   const chgShowPrec = (e) => {
//     setShowPrec(e.target.checked);
//   };

//   const resetZoom = () => {
//     // 复位到适配居中
//     const img = imgRef.current;
//     const cont = containerRef.current;
//     if (img && cont) {
//       const rect = cont.getBoundingClientRect();
//       const scaleX = rect.width / img.width;
//       const scaleY = rect.height / img.height;
//       const initScale = Math.min(scaleX, scaleY, 1);
//       const scaledW = img.width * initScale;
//       const scaledH = img.height * initScale;
//       const initOffsetX = (rect.width - scaledW) / 2;
//       const initOffsetY = (rect.height - scaledH) / 2;

//       scaleRef.current = initScale;
//       offsetRef.current = { x: initOffsetX, y: initOffsetY };
//       setScale(initScale);
//       setOffset({ x: initOffsetX, y: initOffsetY });
//       scheduleDraw();
//     } else {
//       setScaleKeepCenter(1);
//       offsetRef.current = { x: 0, y: 0 };
//       setOffset({ x: 0, y: 0 });
//       scheduleDraw();
//     }
//   };

//   return (
//     <div className={styles.result}>
//       <Card
//         title={
//           <Space>
//             <EyeOutlined />
//             标注结果可视化
//             <Tag color="blue">{filteredDetections.length} 个检测目标</Tag>
//           </Space>
//         }
//         extra={
//           <div className={styles.extra}>
//             <Space>
//               <span>缩放:</span>
//               <Button
//                 size="small"
//                 icon={<ZoomOutOutlined />}
//                 onClick={() => setScaleKeepCenter(Math.max(MIN_SCALE, +(scale / 1.1).toFixed(3)))}
//               />
//               <Slider
//                 min={MIN_SCALE}
//                 max={MAX_SCALE}
//                 step={0.01}
//                 value={scale}
//                 onChange={(v) => setScaleKeepCenter(v)}
//                 style={{ width: 120 }}
//                 tooltip={{ formatter: (v) => `${Math.round(v * 100)}%` }}
//               />
//               <Button
//                 size="small"
//                 icon={<ZoomInOutlined />}
//                 onClick={() => setScaleKeepCenter(Math.min(MAX_SCALE, +(scale * 1.1).toFixed(3)))}
//               />
//             </Space>
//             <Space>
//               <Button size="small" icon={<RedoOutlined />} onClick={() => resetZoom()}>
//                 复位
//               </Button>
//             </Space>
//             <Space>
//               <span>类别:</span>
//               <Select
//                 value={selectedClass}
//                 onChange={setSelectedClass}
//                 style={{ width: 120 }}
//                 options={classes.map((cls) => ({ value: cls, label: LABEL[cls] }))}
//               />
//             </Space>
//             <Space>
//               <Checkbox className={styles.checkbox} checked={showPrec} onChange={chgShowPrec}>
//                 显示置信度
//               </Checkbox>
//             </Space>
//             <Space>
//               <span>置信度:</span>
//               <Slider
//                 min={0.1}
//                 max={1}
//                 step={0.01}
//                 value={confidenceThreshold}
//                 onChange={(v) => setConfidenceThreshold(v)}
//                 style={{ width: 120 }}
//                 tooltip={{ formatter: (v) => `${Math.round(v * 100)}%` }}
//               />
//             </Space>
//             <Space>
//               <Button type="primary" danger onClick={close} size="small">
//                 返回
//               </Button>
//             </Space>
//           </div>
//         }
//       >
//         <div className={styles.canvasContainer}>
//           <div
//             ref={containerRef}
//             className={styles.canvas}
//             onMouseDown={onMouseDown}
//             onDragStart={(e) => e.preventDefault()}
//             style={{ cursor: dragging ? "grabbing" : "grab" }}
//           >
//             <canvas
//               ref={canvasRef}
//               style={{
//                 display: "block",
//                 width: "100%",
//                 height: "100%"
//               }}
//             />
//           </div>

//           <div className={styles.listContainer}>
//             <span>检测目标列表</span>

//             <div className={styles.list}>
//               {filteredDetections.map((det, i) => (
//                 <div key={det.id} className={styles.listItem} onClick={() => handleDetectionClick(det)}>
//                   <i className={styles.id}>{i + 1}</i>
//                   <span className={styles.tag}>{LABEL[det.cls]}</span>
//                   {showPrec && <span className={styles.score}>{(det.score * 100).toFixed(1)}%</span>}
//                 </div>
//               ))}
//             </div>
//           </div>
//         </div>
//       </Card>
//     </div>
//   );
// };

// export default AnnotationCanvas;

// components/AnnotationCanvas.js
import React, { useRef, useEffect, useState, useMemo } from "react";
import { Card, Tag, Space, Slider, Select, Button, message, Checkbox, Modal } from "antd";
import { EyeOutlined, ZoomInOutlined, ZoomOutOutlined, RedoOutlined } from "@ant-design/icons";
import styles from "./result.module.less";
import { get } from "@/util/request";
import { API_SERVER } from "@/constant/apis";
import * as urls from "@/constant/urls";
import { LABEL } from "@/constant/data";

const MIN_SCALE = 0.2;
const MAX_SCALE = 5;

const toUrl = (o) => `${API_SERVER}/converted/${o.id}/${o.png_path}`;

const AnnotationCanvas = ({ id, close }) => {
  const canvasRef = useRef(null);
  const containerRef = useRef(null);

  // UI 相关
  const [scale, setScale] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);

  const [selectedClass, setSelectedClass] = useState("全部");
  const [confidenceThreshold, setConfidenceThreshold] = useState(0.9);
  const [imgNatural, setImgNatural] = useState({ w: 0, h: 0 });
  const imgNaturalRef = useRef({ w: 0, h: 0 });

  const [loading, setLoading] = useState(false);
  const [detections, setDetections] = useState([]);
  const [imageUrl, setImageUrl] = useState("");
  const [showPrec, setShowPrec] = useState(false);
  const showPrecRef = useRef(true);

  // 拖拽
  const dragStartRef = useRef({ x: 0, y: 0 });

  // 高频绘制 ref
  const imgRef = useRef(null);
  const scaleRef = useRef(1);
  const offsetRef = useRef({ x: 0, y: 0 });
  const detsRef = useRef([]);
  const animRef = useRef(0);

  // —— 新增：右键菜单与编辑 Modal 状态 —— //
  const [ctxMenu, setCtxMenu] = useState({ visible: false, x: 0, y: 0, det: null });
  const [editState, setEditState] = useState({ open: false, det: null, value: null });

  /** rAF 调度 */
  const scheduleDraw = () => {
    if (animRef.current) cancelAnimationFrame(animRef.current);
    animRef.current = requestAnimationFrame(() => {
      animRef.current = 0;
      draw();
    });
  };

  const ensureCanvasPixelSize = () => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;
    const rect = container.getBoundingClientRect();
    const nextW = Math.max(100, Math.floor(rect.width));
    const nextH = Math.max(200, Math.floor(rect.height));
    if (canvas.width !== nextW) canvas.width = nextW;
    if (canvas.height !== nextH) canvas.height = nextH;
  };

  /** 绘制 */
  const draw = () => {
    const canvas = canvasRef.current;
    const img = imgRef.current;
    const { w: natW, h: natH } = imgNaturalRef.current;
    if (!canvas || !img || !natW || !natH) return;

    const ctx = canvas.getContext("2d");
    const { width, height } = canvas;
    ctx.clearRect(0, 0, width, height);

    const s = scaleRef.current;
    const { x: ox, y: oy } = offsetRef.current;

    const drawW = natW * s;
    const drawH = natH * s;

    ctx.drawImage(img, ox, oy, drawW, drawH);

    // 画框
    for (const det of detsRef.current) {
      const { x1, y1, x2, y2, score, cls } = det;

      const sx1 = x1 * s + ox;
      const sy1 = y1 * s + oy;
      const sx2 = x2 * s + ox;
      const sy2 = y2 * s + oy;

      const color = `rgb(180,0,0)`;

      ctx.beginPath();
      ctx.rect(sx1, sy1, sx2 - sx1, sy2 - sy1);
      ctx.lineWidth = 2;
      ctx.strokeStyle = color;
      ctx.stroke();

      ctx.fillStyle = "rgba(180,0,0,0.12)";
      ctx.fill();

      const label = showPrecRef.current ? `${LABEL[cls]} ${(score * 100).toFixed(1)}%` : LABEL[cls];
      ctx.font = "12px Arial";
      const tw = ctx.measureText(label).width + 8;
      const th = 18;
      ctx.fillStyle = color;
      ctx.fillRect(sx1, sy1 - th, tw, th);
      ctx.fillStyle = "#fff";
      ctx.fillText(label, sx1 + 4, sy1 - 5);
    }
  };

  /** 获取项目数据 */
  const fetchProject = async () => {
    try {
      setLoading(true);
      const r = await get(`${urls.API_PROJECT}?id=${id}`);

      setImageUrl(toUrl(r) || "");
      const dets = r.data || [];
      setDetections(Array.isArray(dets) ? dets : []);

      message.success("获取工程成功");
    } catch (error) {
      console.error("获取工程失败:", error);
      message.error("获取工程失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchProject();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    showPrecRef.current = showPrec;
    scheduleDraw();
  }, [showPrec]);

  /** 类别列表（用于顶部筛选下拉） */
  const classes = useMemo(() => {
    const uniqueClasses = Array.from(new Set(detections.map((d) => d.cls)));
    return ["全部", ...uniqueClasses];
  }, [detections]);

  /** 过滤后的检测目标（用于显示与命中判定） */
  const filteredDetections = useMemo(() => {
    return detections.filter(
      (det) => (selectedClass === "全部" || det.cls === selectedClass) && det.score >= confidenceThreshold
    );
  }, [detections, selectedClass, confidenceThreshold]);

  /** 图片加载与初始居中 */
  useEffect(() => {
    if (!imageUrl) return;

    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      imgRef.current = img;
      imgNaturalRef.current = { w: img.width, h: img.height };
      setImgNatural({ w: img.width, h: img.height });

      const container = containerRef.current;
      if (container) {
        const rect = container.getBoundingClientRect();
        const cw = rect.width;
        const ch = rect.height;
        const scaleX = cw / img.width;
        const scaleY = ch / img.height;
        const initScale = Math.min(scaleX, scaleY, 1);

        const scaledW = img.width * initScale;
        const scaledH = img.height * initScale;
        const initOffsetX = (cw - scaledW) / 2;
        const initOffsetY = (ch - scaledH) / 2;

        setScale(initScale);
        setOffset({ x: initOffsetX, y: initOffsetY });
        scaleRef.current = initScale;
        offsetRef.current = { x: initOffsetX, y: initOffsetY };
      }
      ensureCanvasPixelSize();
      draw();
    };
    img.src = imageUrl;
  }, [imageUrl]);

  /** 同步 detsRef 并重绘 */
  useEffect(() => {
    detsRef.current = filteredDetections;
    scheduleDraw();
  }, [filteredDetections]);

  // 初始 canvas 像素尺寸
  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;
    const rect = container.getBoundingClientRect();
    canvas.width = Math.max(100, Math.floor(rect.width));
    canvas.height = Math.max(200, Math.floor(rect.height));
  }, []);

  /** 鼠标拖拽 */
  const onMouseDown = (e) => {
    if (e.button !== 0) return; // 仅左键拖拽
    setDragging(true);
    dragStartRef.current = {
      x: e.clientX - offsetRef.current.x,
      y: e.clientY - offsetRef.current.y
    };
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
  };

  const onMouseMove = (e) => {
    offsetRef.current = {
      x: e.clientX - dragStartRef.current.x,
      y: e.clientY - dragStartRef.current.y
    };
    scheduleDraw();
  };

  const onMouseUp = () => {
    setDragging(false);
    setOffset(offsetRef.current);
    window.removeEventListener("mousemove", onMouseMove);
    window.removeEventListener("mouseup", onMouseUp);
  };

  /** 右键菜单：命中检测框并弹出菜单 */
  const onContextMenu = (e) => {
    e.preventDefault();
    if (!containerRef.current) return;

    const rect = containerRef.current.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;

    const det = findDetAtCanvasPoint(px, py);
    if (det) {
      setCtxMenu({ visible: true, x: px, y: py, det });
    } else {
      setCtxMenu({ visible: false, x: 0, y: 0, det: null });
    }
  };

  /** 将画布点位反算到图片坐标并命中可见标注 */
  const findDetAtCanvasPoint = (px, py) => {
    const s = scaleRef.current;
    const { x: ox, y: oy } = offsetRef.current;

    // 画布点 → 图片原始坐标
    const ix = (px - ox) / s;
    const iy = (py - oy) / s;

    // 从上往下找（后画的在上层，这里用反向遍历更像“顶层命中”）
    for (let i = detsRef.current.length - 1; i >= 0; i--) {
      const d = detsRef.current[i];
      if (ix >= d.x1 && ix <= d.x2 && iy >= d.y1 && iy <= d.y2) {
        return d;
      }
    }
    return null;
  };

  /** 点击列表项 → 平移至中心 */
  const handleDetectionClick = (det) => {
    const cont = containerRef.current;
    if (!cont) return;

    const cx = cont.clientWidth / 2;
    const cy = cont.clientHeight / 2;

    const s = scaleRef.current;
    const { x: ox, y: oy } = offsetRef.current;

    const sx1 = det.x1 * s + ox;
    const sy1 = det.y1 * s + oy;
    const sx2 = det.x2 * s + ox;
    const sy2 = det.y2 * s + oy;

    const bx = (sx1 + sx2) / 2;
    const by = (sy1 + sy2) / 2;

    const nx = ox + (cx - bx);
    const ny = oy + (cy - by);

    offsetRef.current = { x: nx, y: ny };
    setOffset({ x: nx, y: ny });
    scheduleDraw();
  };

  const chgShowPrec = (e) => setShowPrec(e.target.checked);

  const resetZoom = () => {
    const img = imgRef.current;
    const cont = containerRef.current;
    if (img && cont) {
      const rect = cont.getBoundingClientRect();
      const scaleX = rect.width / img.width;
      const scaleY = rect.height / img.height;
      const initScale = Math.min(scaleX, scaleY, 1);
      const scaledW = img.width * initScale;
      const scaledH = img.height * initScale;
      const initOffsetX = (rect.width - scaledW) / 2;
      const initOffsetY = (rect.height - scaledH) / 2;

      scaleRef.current = initScale;
      offsetRef.current = { x: initOffsetX, y: initOffsetY };
      setScale(initScale);
      setOffset({ x: initOffsetX, y: initOffsetY });
      scheduleDraw();
    } else {
      setScaleKeepCenter(1);
      offsetRef.current = { x: 0, y: 0 };
      setOffset({ x: 0, y: 0 });
      scheduleDraw();
    }
  };

  /** 中心缩放 */
  const setScaleKeepCenter = (newScale) => {
    const cont = containerRef.current;
    if (!cont) {
      scaleRef.current = newScale;
      setScale(newScale);
      scheduleDraw();
      return;
    }
    const rect = cont.getBoundingClientRect();
    const cx = rect.width / 2;
    const cy = rect.height / 2;

    const currScale = scaleRef.current;
    const { x: ox, y: oy } = offsetRef.current;

    const nx = cx - ((cx - ox) / currScale) * newScale;
    const ny = cy - ((cy - oy) / currScale) * newScale;

    scaleRef.current = newScale;
    offsetRef.current = { x: nx, y: ny };
    setScale(newScale);
    setOffset({ x: nx, y: ny });
    scheduleDraw();
  };

  /** —— 新增：菜单项处理 —— */
  const handleMenuEdit = () => {
    if (!ctxMenu.det) return;
    setEditState({ open: true, det: ctxMenu.det, value: ctxMenu.det.cls });
    setCtxMenu({ visible: false, x: 0, y: 0, det: null });
  };

  const handleMenuDelete = () => {
    if (!ctxMenu.det) return;
    const idToDel = ctxMenu.det.id;
    setDetections((prev) => prev.filter((d) => d.id !== idToDel));
    setCtxMenu({ visible: false, x: 0, y: 0, det: null });
    message.success("已删除该标注");
  };

  /** —— 新增：编辑保存 —— */
  const handleEditSave = () => {
    const det = editState.det;
    const newCls = editState.value;
    if (!det) return;
    setDetections((prev) => prev.map((d) => (d.id === det.id ? { ...d, cls: newCls } : d)));
    setEditState({ open: false, det: null, value: null });
    message.success("已更新标注类别");
  };

  useEffect(() => {
    if (!ctxMenu.visible) return;
    const onDocClick = (e) => {
      const menuEl = document.getElementById("ctx-menu");
      if (!menuEl || !menuEl.contains(e.target)) {
        setCtxMenu((m) => ({ ...m, visible: false }));
      }
    };
    document.addEventListener("click", onDocClick, true);
    return () => document.removeEventListener("click", onDocClick, true);
  }, [ctxMenu.visible]);

  // 滚动缩放
  useEffect(() => {
    const cont = containerRef.current;
    const cvs = canvasRef.current;
    if (!cont || !cvs) return;

    // 通用缩放处理函数
    const handleWheel = (e, rectSource) => {
      if (!canvasRef.current) return;
      // 阻止页面滚动，保证只触发缩放
      e.preventDefault();

      // 选择用于计算鼠标相对坐标的元素（与监听对象一致）
      const rect = rectSource.getBoundingClientRect();
      const mx = e.clientX - rect.left;
      const my = e.clientY - rect.top;

      const dir = e.deltaY < 0 ? 1 : -1;
      const zoom = 1 + dir * 0.12;

      const currScale = scaleRef.current;
      const newScaleRaw = currScale * zoom;
      const newScale = Math.max(MIN_SCALE, Math.min(MAX_SCALE, newScaleRaw));
      if (newScale === currScale) return;

      const { x: ox, y: oy } = offsetRef.current;
      const nx = mx - ((mx - ox) / currScale) * newScale;
      const ny = my - ((my - oy) / currScale) * newScale;

      scaleRef.current = newScale;
      offsetRef.current = { x: nx, y: ny };

      // 立即绘制一帧，手感更跟手
      if (animRef.current) {
        cancelAnimationFrame(animRef.current);
        animRef.current = 0;
      }
      draw();

      // 同步 UI（轻量）
      setScale(newScale);
      setOffset({ x: nx, y: ny });
    };

    // 分别挂在 container 与 canvas 上（都用 passive:false）
    const onWheelContainer = (e) => handleWheel(e, cont);
    const onWheelCanvas = (e) => handleWheel(e, cvs);

    cont.addEventListener("wheel", onWheelContainer, { passive: false });
    cvs.addEventListener("wheel", onWheelCanvas, { passive: false });

    return () => {
      cont.removeEventListener("wheel", onWheelContainer);
      cvs.removeEventListener("wheel", onWheelCanvas);
    };
  }, []);

  // 所有可选类别（用于编辑 Select），从 LABEL 中取键，避免“当前图片中未出现的类无法选”的问题
  const allClassOptions = useMemo(() => Object.keys(LABEL).map((k) => ({ value: k, label: LABEL[k] })), []);

  // 新增：canvas 右键处理（使用 canvas 自身的 bounding rect）
  const onCanvasContextMenu = (e) => {
    e.preventDefault();
    const canvas = canvasRef.current;
    if (!canvas) return;

    const rect = canvas.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;

    const det = findDetAtCanvasPoint(px, py); // 命中当前可见框
    if (det) {
      // 菜单定位到容器坐标系（容器与 canvas 同原点，这里直接用 px/py 即可）
      setCtxMenu({ visible: true, x: px, y: py, det });
    } else {
      // 命不中则不弹，或你也可选择弹出仅“删除/编辑”禁用的菜单
      setCtxMenu({ visible: false, x: 0, y: 0, det: null });
    }
  };

  return (
    <div className={styles.result}>
      <Card
        title={
          <Space>
            <EyeOutlined />
            标注结果可视化
            <Tag color="blue">{filteredDetections.length} 个检测目标</Tag>
          </Space>
        }
        extra={
          <div className={styles.extra}>
            <Space>
              <span>缩放:</span>
              <Button
                size="small"
                icon={<ZoomOutOutlined />}
                onClick={() => setScaleKeepCenter(Math.max(MIN_SCALE, +(scale / 1.1).toFixed(3)))}
              />
              <Slider
                min={MIN_SCALE}
                max={MAX_SCALE}
                step={0.01}
                value={scale}
                onChange={(v) => setScaleKeepCenter(v)}
                style={{ width: 120 }}
                tooltip={{ formatter: (v) => `${Math.round(v * 100)}%` }}
              />
              <Button
                size="small"
                icon={<ZoomInOutlined />}
                onClick={() => setScaleKeepCenter(Math.min(MAX_SCALE, +(scale * 1.1).toFixed(3)))}
              />
            </Space>
            <Space>
              <Button size="small" icon={<RedoOutlined />} onClick={resetZoom}>
                复位
              </Button>
            </Space>
            <Space>
              <span>类别:</span>
              <Select
                value={selectedClass}
                onChange={setSelectedClass}
                style={{ width: 120 }}
                options={classes.map((cls) => ({ value: cls, label: LABEL[cls] }))}
              />
            </Space>
            <Space>
              <Checkbox className={styles.checkbox} checked={showPrec} onChange={chgShowPrec}>
                显示置信度
              </Checkbox>
            </Space>
            <Space>
              <span>置信度:</span>
              <Slider
                min={0.1}
                max={1}
                step={0.01}
                value={confidenceThreshold}
                onChange={(v) => setConfidenceThreshold(v)}
                style={{ width: 120 }}
                tooltip={{ formatter: (v) => `${Math.round(v * 100)}%` }}
              />
            </Space>
            <Space>
              <Button type="primary" danger onClick={close} size="small">
                返回
              </Button>
            </Space>
          </div>
        }
      >
        <div className={styles.canvasContainer}>
          <div
            ref={containerRef}
            className={styles.canvas}
            onMouseDown={onMouseDown}
            onDragStart={(e) => e.preventDefault()}
            style={{ cursor: dragging ? "grabbing" : "grab", position: "relative" }}
          >
            <canvas
              ref={canvasRef}
              onContextMenu={onCanvasContextMenu} // ← 新增：直接绑在 canvas 上
              style={{ display: "block", width: "100%", height: "100%" }}
            />
            {/* —— 新增：自定义右键菜单 —— */}
            {ctxMenu.visible && (
              <div
                id="ctx-menu"
                style={{
                  position: "absolute",
                  left: ctxMenu.x,
                  top: ctxMenu.y,
                  background: "#fff",
                  border: "1px solid rgba(0,0,0,0.12)",
                  boxShadow: "0 6px 16px rgba(0,0,0,0.15)",
                  borderRadius: 8,
                  overflow: "hidden",
                  zIndex: 10,
                  minWidth: 120
                }}
                onContextMenu={(e) => e.preventDefault()}
              >
                <div style={{ padding: "8px 12px", cursor: "pointer" }} onClick={handleMenuEdit}>
                  编辑
                </div>
                <div style={{ padding: "8px 12px", cursor: "pointer", color: "#cf1322" }} onClick={handleMenuDelete}>
                  删除
                </div>
              </div>
            )}
          </div>

          <div className={styles.listContainer}>
            <span>检测目标列表</span>
            <div className={styles.list}>
              {filteredDetections.map((det, i) => (
                <div key={det.id} className={styles.listItem} onClick={() => handleDetectionClick(det)}>
                  <i className={styles.id}>{i + 1}</i>
                  <span className={styles.tag}>{LABEL[det.cls]}</span>
                  {showPrec && <span className={styles.score}>{(det.score * 100).toFixed(1)}%</span>}
                </div>
              ))}
            </div>
          </div>
        </div>
      </Card>

      {/* —— 新增：编辑 Modal —— */}
      <Modal
        title="编辑标注类别"
        open={editState.open}
        onOk={handleEditSave}
        onCancel={() => setEditState({ open: false, det: null, value: null })}
        okText="保存"
        cancelText="取消"
        destroyOnClose
      >
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span>类别：</span>
          <Select
            style={{ flex: 1 }}
            value={editState.value}
            onChange={(v) => setEditState((s) => ({ ...s, value: v }))}
            options={allClassOptions}
            showSearch
            optionFilterProp="label"
          />
        </div>
      </Modal>
    </div>
  );
};

export default AnnotationCanvas;
