import React, { useRef, useEffect, useState, useMemo } from "react";
import { Card, Tag, Space, Slider, Select, Button, message, Checkbox, Modal, Radio } from "antd";
import { EyeOutlined, ZoomInOutlined, ZoomOutOutlined, RedoOutlined } from "@ant-design/icons";
import styles from "./canvas.module.less";
import { get, post } from "@/util/request";
import { API_SERVER } from "@/constant/apis";
import * as urls from "@/constant/urls";
import { filterYoloObjects, findOverlapGroups, calcRectArea, maxminArea } from "@/util/fn";
import cls from "classnames";
// import { LABEL } from "@/constant/data";

const MIN_SCALE = 0.2;
const MAX_SCALE = 5;
const SEL_COLOR = "rgba(1, 151, 74, 1)";

const toUrl = (o) => `${API_SERVER}/converted/${o.id}/${o.png_path}`;

const AnnotationCanvas = ({ id, close }) => {
  const canvasRef = useRef(null);
  const containerRef = useRef(null);

  // UI 相关
  const [scale, setScale] = useState(1);
  const [offset, setOffset] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);

  const [selectedClass, setSelectedClass] = useState("全部");
  const [confidenceThreshold, setConfidenceThreshold] = useState(0);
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

  const [marks, setMarks] = useState([]);
  const [tabIndex, setTabIndex] = useState(0);

  // —— 新增：右键菜单与编辑 Modal 状态 —— //
  const [ctxMenu, setCtxMenu] = useState({ visible: false, x: 0, y: 0, det: null });
  const [editState, setEditState] = useState({ open: false, det: null, value: null });

  // —— 选择相关 —— //
  const isSelectingRef = useRef(false); // 是否处于框选中
  const selStartRef = useRef({ x: 0, y: 0 }); // 选择起点（图片坐标）
  const selRectRef = useRef(null); // 当前选择框（图片坐标 {x1,y1,x2,y2}）
  const selectedIdsRef = useRef(new Set()); // 已选中的 id 集合（可见集里）

  // —— 新建模式相关 —— //
  const [creating, setCreating] = useState(false); // 是否处于新建模式
  const createStartRef = useRef(null); // { x, y } 图片坐标
  const createRectRef = useRef(null); // { x1,y1,x2,y2 } 图片坐标

  // // —— 新增：智能分析相关 —— //
  // const [showSmart, setShowSmart] = useState(false);

  const [selMode, setSelMode] = useState(0);
  const [selArea, setSelArea] = useState(10);
  const [selOverlap, setSelOverlap] = useState(10);
  const [selRatio, setSelRatio] = useState([1, 1.2]);
  const [selSize, setSelSize] = useState([1, 100]);

  const clampRectToImage = (r) => {
    const { w, h } = imgNaturalRef.current || { w: 0, h: 0 };
    if (!w || !h) return normalizeRect(r);
    return normalizeRect({
      x1: Math.max(0, Math.min(w, r.x1)),
      y1: Math.max(0, Math.min(h, r.y1)),
      x2: Math.max(0, Math.min(w, r.x2)),
      y2: Math.max(0, Math.min(h, r.y2))
    });
  };

  const genId = () => `det_${Date.now().toString(36)}_${Math.round(Math.random() * 1e6).toString(36)}`;

  const normalizeRect = (r) => ({
    x1: Math.min(r.x1, r.x2),
    y1: Math.min(r.y1, r.y2),
    x2: Math.max(r.x1, r.x2),
    y2: Math.max(r.y1, r.y2)
  });

  const rectIntersect = (a, b) => !(a.x2 < b.x1 || a.x1 > b.x2 || a.y2 < b.y1 || a.y1 > b.y2);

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
      const { x1, y1, x2, y2, score, cls, id } = det;

      const sx1 = x1 * s + ox;
      const sy1 = y1 * s + oy;
      const sx2 = x2 * s + ox;
      const sy2 = y2 * s + oy;

      const selected = selectedIdsRef.current.has(id);
      // 选中标注改为红色（边框+填充）
      const color = selected ? SEL_COLOR : markMap.get(cls)?.clr;
      const fill = selected ? "rgba(255,0,0,0.12)" : "rgba(180,0,0,0.12)";

      ctx.beginPath();
      ctx.rect(sx1, sy1, sx2 - sx1, sy2 - sy1);
      ctx.lineWidth = 2;
      ctx.strokeStyle = color;
      ctx.stroke();

      ctx.fillStyle = fill;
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

    // 画选择框（如果存在）
    if (selRectRef.current) {
      const r = normalizeRect(selRectRef.current);
      const rsx1 = r.x1 * s + ox;
      const rsy1 = r.y1 * s + oy;
      const rsx2 = r.x2 * s + ox;
      const rsy2 = r.y2 * s + oy;

      ctx.save();
      ctx.setLineDash([6, 6]);
      ctx.lineWidth = 2;
      ctx.strokeStyle = "rgb(0,180,0)"; // 选择框保持绿色，便于区分
      ctx.strokeRect(rsx1, rsy1, rsx2 - rsx1, rsy2 - rsy1);
      ctx.restore();
    }

    // 新建模式：渲染正在拖拽的临时矩形（蓝色虚线+半透明）
    if (creating && createRectRef.current) {
      const s = scaleRef.current;
      const { x: ox, y: oy } = offsetRef.current;
      const r = normalizeRect(createRectRef.current);
      const sx1 = r.x1 * s + ox;
      const sy1 = r.y1 * s + oy;
      const sx2 = r.x2 * s + ox;
      const sy2 = r.y2 * s + oy;
      ctx.save();
      ctx.setLineDash([6, 6]);
      ctx.lineWidth = 2;
      ctx.strokeStyle = "rgb(30,144,255)"; // DodgerBlue
      ctx.fillStyle = "rgba(30,144,255,0.15)";
      ctx.strokeRect(sx1, sy1, sx2 - sx1, sy2 - sy1);
      ctx.fillRect(sx1, sy1, sx2 - sx1, sy2 - sy1);
      ctx.restore();
    }
  };

  /** 获取项目数据 */
  const fetchProject = async () => {
    try {
      setLoading(true);
      const r = await get(`${urls.API_PROJECT}?id=${id}`);

      setImageUrl(toUrl(r) || "");
      const dets = r.data || [];

      setSelSize(maxminArea(dets));
      setDetections(dets);

      message.success("获取工程成功");
    } catch (error) {
      console.error("获取工程失败:", error);
      message.error("获取工程失败");
    } finally {
      setLoading(false);
    }
  };

  /** 获取标注数据 */
  const fetchMark = async () => {
    try {
      setLoading(true);
      const r = await get(urls.API_MARK_LIST);
      setMarks(Array.isArray(r.data) ? r.data : []);
    } catch (error) {
      console.error("获取标注失败:", error);
      message.error("获取标注失败");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchProject();
    fetchMark();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    showPrecRef.current = showPrec;
    scheduleDraw();
  }, [showPrec]);

  // 将 marks 映射为 cls → mark
  const markMap = useMemo(() => {
    const m = new Map();
    marks.forEach((mk) => m.set(mk.cls, mk));
    return m;
  }, [marks]);

  // 基于所有 detections 统计数量与金额
  const priceRows = useMemo(() => {
    const cnt = new Map(); // cls → 数量
    detections.forEach((d) => {
      cnt.set(d.cls, (cnt.get(d.cls) || 0) + 1);
    });
    const rows = [];
    cnt.forEach((qty, cls) => {
      const mk = markMap.get(cls);
      if (!mk) return; // 无标注定义则跳过
      const unit = Number(mk.price) || 0;
      rows.push({
        cls,
        name: mk.name || `类${cls}`,
        qty,
        unitPrice: unit,
        total: unit * qty
      });
    });
    // 可按名称排序，稳定输出
    rows.sort((a, b) => String(a.name).localeCompare(String(b.name), "zh-Hans-CN"));
    return rows;
  }, [detections, markMap]);

  const grandTotal = useMemo(() => priceRows.reduce((s, r) => s + r.total, 0), [priceRows]);

  /** 类别列表（用于顶部筛选下拉） */
  const LABEL = useMemo(() => {
    const labelMap = {};
    marks.forEach((mark) => {
      labelMap[mark.cls] = mark.name;
    });
    return labelMap;
  }, [marks]);

  /** 类别列表（用于顶部筛选下拉） */
  const classes = useMemo(() => {
    const uniqueClasses = Array.from(new Set(marks.map((d) => d.cls)));
    return ["全部", ...uniqueClasses];
  }, [marks]);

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
  }, [filteredDetections, marks]);

  // 初始 canvas 像素尺寸
  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;
    const rect = container.getBoundingClientRect();
    canvas.width = Math.max(100, Math.floor(rect.width));
    canvas.height = Math.max(200, Math.floor(rect.height));
  }, []);

  // 键盘 Delete/Backspace 删除所选
  useEffect(() => {
    const onKeyDown = (e) => {
      // 创建态下 ESC：取消新建
      if (e.key === "Escape" && creating) {
        setCreating(false);
        createStartRef.current = null;
        createRectRef.current = null;
        scheduleDraw();
        message.info("已取消新建");
        return;
      }

      // ESC：清空所有选中与框选
      if (e.key === "Escape") {
        if (selectedIdsRef.current.size || selRectRef.current) {
          selectedIdsRef.current.clear();
          selRectRef.current = null;
          scheduleDraw();
          message.info("已取消选择");
        }
        return;
      }

      if (e.key !== "Delete" && e.key !== "Backspace") return;
      const ids = Array.from(selectedIdsRef.current || []);
      if (!ids.length) return;

      setDetections(detections.filter((item) => !new Set(ids).has(item.id)));

      // 清空选择态与选择框，并重绘
      selectedIdsRef.current.clear();
      selRectRef.current = null;
      scheduleDraw();
      message.success(`已删除 ${ids.length} 个标注`);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [detections, creating, marks]);

  /** 鼠标按下：Ctrl+左键 → 框选；普通左键 → 拖拽 */
  const onMouseDown = (e) => {
    if (e.button !== 0) return;

    // —— 创建态：记录起点并进入预览 —— //
    if (creating) {
      const cont = containerRef.current;
      const rect = cont.getBoundingClientRect();
      const px = e.clientX - rect.left;
      const py = e.clientY - rect.top;
      const s = scaleRef.current;
      const { x: ox, y: oy } = offsetRef.current;
      const ix = (px - ox) / s;
      const iy = (py - oy) / s;
      createStartRef.current = { x: ix, y: iy };
      createRectRef.current = { x1: ix, y1: iy, x2: ix, y2: iy };
      window.addEventListener("mousemove", onMouseMove);
      window.addEventListener("mouseup", onMouseUp);
      scheduleDraw();
      return;
    }

    // 计算画布内坐标 → 转为图片原始坐标
    const cont = containerRef.current;
    const rect = cont.getBoundingClientRect();
    const px = e.clientX - rect.left;
    const py = e.clientY - rect.top;
    const s = scaleRef.current;
    const { x: ox, y: oy } = offsetRef.current;
    const ix = (px - ox) / s;
    const iy = (py - oy) / s;

    if (e.ctrlKey) {
      // 进入框选模式
      isSelectingRef.current = true;
      selStartRef.current = { x: ix, y: iy };
      selRectRef.current = { x1: ix, y1: iy, x2: ix, y2: iy }; // 初始 0 大小
      window.addEventListener("mousemove", onMouseMove);
      window.addEventListener("mouseup", onMouseUp);
      scheduleDraw();
      return;
    }

    // 普通拖拽平移
    setDragging(true);
    dragStartRef.current = {
      x: e.clientX - offsetRef.current.x,
      y: e.clientY - offsetRef.current.y
    };
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
  };

  const onMouseMove = (e) => {
    // 创建态：更新预览矩形
    if (creating && createStartRef.current) {
      const cont = containerRef.current;
      const rect = cont.getBoundingClientRect();
      const px = e.clientX - rect.left;
      const py = e.clientY - rect.top;
      const s = scaleRef.current;
      const { x: ox, y: oy } = offsetRef.current;
      const ix = (px - ox) / s;
      const iy = (py - oy) / s;
      createRectRef.current = clampRectToImage({
        x1: createStartRef.current.x,
        y1: createStartRef.current.y,
        x2: ix,
        y2: iy
      });
      scheduleDraw();
      return;
    }

    if (isSelectingRef.current) {
      const cont = containerRef.current;
      const rect = cont.getBoundingClientRect();
      const px = e.clientX - rect.left;
      const py = e.clientY - rect.top;
      const s = scaleRef.current;
      const { x: ox, y: oy } = offsetRef.current;
      const ix = (px - ox) / s;
      const iy = (py - oy) / s;

      // 更新选择框
      selRectRef.current = normalizeRect({
        x1: selStartRef.current.x,
        y1: selStartRef.current.y,
        x2: ix,
        y2: iy
      });

      // 计算命中：仅对当前可见目标（detsRef.current）
      const hitIds = new Set();
      for (const d of detsRef.current) {
        const r = { x1: d.x1, y1: d.y1, x2: d.x2, y2: d.y2 };
        if (rectIntersect(r, selRectRef.current)) hitIds.add(d.id);
      }
      selectedIdsRef.current = hitIds;

      scheduleDraw();
      return;
    }

    // 拖拽平移
    offsetRef.current = {
      x: e.clientX - dragStartRef.current.x,
      y: e.clientY - dragStartRef.current.y
    };
    scheduleDraw();
  };

  const onMouseUp = () => {
    // 创建态：落地新标注并退出创建态
    if (creating && createRectRef.current) {
      const r = normalizeRect(createRectRef.current);
      // 过滤 1px 以内的误触
      if (Math.abs(r.x2 - r.x1) > 1 && Math.abs(r.y2 - r.y1) > 1) {
        const id = genId();
        // 类别：优先用当前筛选类（不为“全部”），否则取 LABEL 的第一个键
        const clsKey = selectedClass !== "全部" ? selectedClass : Object.keys(LABEL)[0] || "unknown";
        const newDet = {
          id,
          cls: clsKey,
          score: 1, // 新建默认 1（或 0），按需调整
          x1: r.x1,
          y1: r.y1,
          x2: r.x2,
          y2: r.y2
        };
        setDetections((prev) => [...prev, newDet]);
        message.success("已新建标注并退出新建模式");
      } else {
        message.info("矩形过小，已取消新建");
      }
      // 清理并退出
      createStartRef.current = null;
      createRectRef.current = null;
      setCreating(false);
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
      scheduleDraw();
      return;
    }

    if (isSelectingRef.current) {
      // 结束框选，但保留 selRectRef.current 与 selectedIdsRef.current（便于按 Del 删除）
      isSelectingRef.current = false;
    } else {
      setDragging(false);
      setOffset(offsetRef.current);
    }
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

  /** —— 智能分析相关 —— */
  const chgShowSmart = (e) => {
    setShowSmart(e.target.checked);
  };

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

  /** —— 菜单项处理 —— */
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

  /** —— 编辑保存 —— */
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
  }, [marks]);

  // 所有可选类别（用于编辑 Select），从 LABEL 中取键，避免“当前图片中未出现的类无法选”的问题
  const allClassOptions = useMemo(() => Object.keys(LABEL).map((k) => ({ value: k, label: LABEL[k] })), [marks]);

  // canvas 右键处理（使用 canvas 自身的 bounding rect）
  const onCanvasContextMenu = (e) => {
    e.preventDefault();
    if (creating) return;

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

  // 保存标注
  const handleSave = async () => {
    try {
      setLoading(true);
      const payload = { id, detections };

      const r = await post(urls.API_DETECTION_SAVE, payload);
      message.success("已保存标注");
    } catch (error) {
      console.error("保存标注失败:", error);
      message.error("保存标注失败");
    } finally {
      setLoading(false);
    }
  };

  /** 点击价格单某行 → 切换类别筛选，并刷新显示 */
  const handlePriceRowClick = (row) => {
    setSelectedClass(row.cls);
  };

  /** 智能选择核心逻辑：根据选择模式和参数选择标注 */
  const handleSmartSelect = () => {
    const { w: imgW, h: imgH } = imgNaturalRef.current;
    const visibleDets = detsRef.current; // 当前可见的标注（已过滤类别和置信度）

    // 检查图片是否加载完成（模式0-3需要）
    if ((!imgW || !imgH) && selMode >= 0 && selMode <= 3) {
      message.warning("图片尚未加载完成，请稍后再试");
      return;
    }

    // 检查是否有可见标注（模式4、5、6需要）- 新增selMode===4
    if ((selMode === 4 || selMode === 5 || selMode === 6) && visibleDets.length === 0) {
      message.warning("当前无可见标注，无法进行筛选");
      selRectRef.current = null; // 清空选择框
      selectedIdsRef.current.clear();
      scheduleDraw();
      return;
    }

    // 模式描述映射（补充索引4：大小区间）
    const modeDesc = [
      "顶部",
      "左侧",
      "右侧",
      "底部",
      "大小区间", // 新增：模式4描述
      "重叠区域",
      "长宽比区间筛选"
    ];
    const selectedIds = new Set();
    let autoSelectRect = null;

    switch (selMode) {
      case 0: // 0-从上：宽度100%，高度selArea%（顶部开始）
        autoSelectRect = {
          x1: 0,
          y1: 0,
          x2: imgW,
          y2: imgH * (selArea / 100)
        };
        break;
      case 1: // 1-从左：高度100%，宽度selArea%（左侧开始）
        autoSelectRect = {
          x1: 0,
          y1: 0,
          x2: imgW * (selArea / 100),
          y2: imgH
        };
        break;
      case 2: // 2-从右：高度100%，宽度selArea%（右侧开始）
        const rightWidth = imgW * (selArea / 100);
        autoSelectRect = {
          x1: imgW - rightWidth,
          y1: 0,
          x2: imgW,
          y2: imgH
        };
        break;
      case 3: // 3-从下：宽度100%，高度selArea%（底部开始）
        const bottomHeight = imgH * (selArea / 100);
        autoSelectRect = {
          x1: 0,
          y1: imgH - bottomHeight,
          x2: imgW,
          y2: imgH
        };
        break;
      // 新增：模式4 - 大小区间选择
      case 4:
        // 解构面积区间（确保 min <= max，避免用户反向拖动滑块）
        const [minSize, maxSize] = selSize;
        const actualMin = Math.min(minSize, maxSize);
        const actualMax = Math.max(minSize, maxSize);

        // 遍历可见标注，计算面积并筛选
        visibleDets.forEach((det) => {
          const detArea = calcRectArea(det); // 计算标注面积（依赖已有的calcRectArea函数）
          // 选择面积在区间内的标注（包含边界）
          if (detArea >= actualMin && detArea <= actualMax) {
            selectedIds.add(det.id);
          }
        });

        // 模式4不需要全局选择框，清空
        autoSelectRect = null;
        break;
      case 5: // 5-重叠区域：重叠超过selOverlap%，排除面积最大的，选择其他
        // 1. 找出所有重叠组
        const overlapGroups = findOverlapGroups(visibleDets, selOverlap);
        if (overlapGroups.length === 0) {
          message.info(`未找到重叠超过${selOverlap}%的标注组`);
          selRectRef.current = null;
          selectedIdsRef.current.clear();
          scheduleDraw();
          return;
        }

        // 2. 处理每个重叠组：排除面积最大的，选择其他
        overlapGroups.forEach((group) => {
          // 找出组内所有标注的详细信息（含面积）
          const groupDets = group.map((id) => {
            const det = visibleDets.find((d) => d.id === id);
            return { ...det, area: calcRectArea(det) };
          });

          // 找出组内面积最大的标注ID
          let maxArea = 0;
          let maxAreaId = group[0];
          groupDets.forEach((det) => {
            if (det.area > maxArea) {
              maxArea = det.area;
              maxAreaId = det.id;
            }
          });

          // 选择组内除最大面积外的所有标注
          group.forEach((id) => {
            if (id !== maxAreaId) {
              selectedIds.add(id);
            }
          });
        });

        // 模式5不需要全局选择框，清空
        autoSelectRect = null;
        break;
      case 6: // 6-长宽比区间筛选：选择长宽比在 [minRatio, maxRatio] 区间内的标注
        // 解构区间值（确保 min <= max）
        const [minRatio, maxRatio] = selRatio;
        const ratioActualMin = Math.min(minRatio, maxRatio);
        const ratioActualMax = Math.max(minRatio, maxRatio);

        // 遍历可见标注，计算长宽比并筛选
        visibleDets.forEach((det) => {
          const width = det.x2 - det.x1; // 标注宽度（x轴跨度）
          const height = det.y2 - det.y1; // 标注高度（y轴跨度）

          // 避免除数为0（异常标注，跳过）
          if (height <= 0.1) return;

          const aspectRatio = width / height; // 长宽比=宽度/高度
          // 选择在区间内的标注（包含边界）
          if (aspectRatio >= ratioActualMin && aspectRatio <= ratioActualMax) {
            selectedIds.add(det.id);
          }
        });

        // 模式6不需要全局选择框，清空
        autoSelectRect = null;
        break;
      default:
        message.error("无效的选择模式");
        return;
    }

    // 处理模式0-3的选择逻辑（保持不变）
    if (selMode >= 0 && selMode <= 3) {
      const clampedRect = clampRectToImage(autoSelectRect);
      visibleDets.forEach((det) => {
        const detRect = { x1: det.x1, y1: det.y1, x2: det.x2, y2: det.y2 };
        if (rectIntersect(detRect, clampedRect)) {
          selectedIds.add(det.id);
        }
      });
      autoSelectRect = clampedRect;
    }

    // 更新选中状态和选择框
    selectedIdsRef.current = selectedIds;
    selRectRef.current = autoSelectRect;
    scheduleDraw();

    // 提示用户选择结果（补充模式4的提示）
    const resultMsg =
      selMode === 4
        ? `智能选择完成：选中面积在${selSize[0].toFixed(0)}-${selSize[1].toFixed(0)}像素²区间内的 ${
            selectedIds.size
          } 个标注`
        : selMode === 5
        ? `智能选择完成：选中重叠超过${selOverlap}%区域内的 ${selectedIds.size} 个标注（已排除每组最大面积标注）`
        : selMode === 6
        ? `智能选择完成：选中长宽比（宽/高）在${selRatio[0].toFixed(1)}-${selRatio[1].toFixed(1)}区间内的 ${
            selectedIds.size
          } 个标注`
        : `智能选择完成：选中${modeDesc[selMode]}${selArea}%区域内的 ${selectedIds.size} 个标注`;

    message.success(resultMsg);
  };

  return (
    <div className={styles.result}>
      <Card
        title={
          <Space>
            <EyeOutlined />
            标注结果可视化
            <Tag color="blue">
              {filteredDetections.length} / {detections.length} 个检测目标
            </Tag>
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
              <Button
                type={creating ? "default" : "primary"}
                style={{ height: 40, width: 120 }}
                onClick={() => {
                  // 进入/退出创建态的切换，不改动原有数据
                  const next = !creating;
                  setCreating(next);
                  // 进入创建态时，清理右键菜单与选择框高亮
                  if (next) {
                    setCtxMenu({ visible: false, x: 0, y: 0, det: null });
                    selectedIdsRef.current.clear();
                    selRectRef.current = null;
                    createStartRef.current = null;
                    createRectRef.current = null;
                    message.info("已进入新建模式：按下确定第一点，拖动预览，松开完成");
                  } else {
                    message.info("已退出新建模式");
                  }
                  scheduleDraw();
                }}
                size="small"
              >
                {creating ? "退出新建" : "新建标识"}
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
            style={{ cursor: creating ? "crosshair" : dragging ? "grabbing" : "grab", position: "relative" }}
          >
            <canvas
              ref={canvasRef}
              onContextMenu={onCanvasContextMenu}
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
            <div className={styles.listHeader}>
              <span onClick={() => setTabIndex(0)}>智能选择</span>
              <span onClick={() => setTabIndex(1)}>检测列表</span>
              <span onClick={() => setTabIndex(2)}>工程价格单</span>
            </div>

            {tabIndex === 0 && (
              <div className={styles.aiSelTools}>
                <div className={cls(styles.item, { [styles.act]: selMode < 4 })}>
                  <i>方位选择【{selArea}%】</i>
                  <Radio.Group value={selMode} onChange={(e) => setSelMode(e.target.value)}>
                    <Radio value={0}>顶部</Radio>
                    <Radio value={1}>左侧</Radio>
                    <Radio value={2}>右侧</Radio>
                    <Radio value={3}>底部</Radio>
                  </Radio.Group>
                  <Slider min={1} max={40} step={0.1} value={selArea} onChange={(v) => setSelArea(v)} />
                </div>
                <div className={cls(styles.item, { [styles.act]: selMode === 4 })} onClick={() => setSelMode(4)}>
                  <i>
                    大小选择【{selSize[0]} - {selSize[1]}】
                  </i>
                  <Slider range min={1} max={20000} step={1} value={selSize} onChange={(v) => setSelSize(v)} />
                </div>
                <div className={cls(styles.item, { [styles.act]: selMode === 5 })} onClick={() => setSelMode(5)}>
                  <i>重叠选择【{selOverlap}%】</i>
                  <Slider min={1} max={100} step={0.1} value={selOverlap} onChange={(v) => setSelOverlap(v)} />
                </div>
                <div className={cls(styles.item, { [styles.act]: selMode === 6 })} onClick={() => setSelMode(6)}>
                  <i>长宽比选择【{selRatio}%】</i>
                  <Slider range min={0.1} max={5} step={0.1} value={selRatio} onChange={(v) => setSelRatio(v)} />
                </div>

                <Button type="primary" block onClick={handleSmartSelect}>
                  智能选择
                </Button>
              </div>
            )}

            {tabIndex === 1 && (
              <div className={styles.listResult}>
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
            )}

            {tabIndex === 2 && (
              <div className={styles.listResult}>
                {/* 每行：名称  * 数量个          小计元 */}
                <div className={styles.price}>
                  {priceRows.length === 0 && <div>暂无可统计的标注</div>}
                  {priceRows.map((r) => (
                    <div key={r.cls} className={styles.priceRow} onClick={() => handlePriceRowClick(r)}>
                      <div className={styles.name}>
                        {r.name} × {r.qty}个
                      </div>
                      <div className={styles.total}>{r.total}.00</div>
                    </div>
                  ))}

                  {/* 分割线 */}
                  {priceRows.length > 0 && <div className={styles.divider}></div>}

                  {/* 总价 */}
                  {priceRows.length > 0 && (
                    <div className={styles.priceRow}>
                      <div className={styles.total}>总价</div>
                      <div className={styles.price}>{grandTotal}.00</div>
                    </div>
                  )}
                </div>
              </div>
            )}

            <div className={styles.fun}>
              <Button type="primary" block onClick={handleSave}>
                保存
              </Button>
              <Button type="primary" block danger onClick={close}>
                返回
              </Button>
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
