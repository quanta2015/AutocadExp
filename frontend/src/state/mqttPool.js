import { atom } from "jotai";

/** === 连接池与数据原子 === */
export const poolAtom = atom(new Map());

// 输出给页面：每 30s 刷一次，形如
export const retAtom = atom([]);

// 内部：消息缓冲区（最近 30s 最新数据），按 dev 聚合
const bufferAtom = atom(new Map());
