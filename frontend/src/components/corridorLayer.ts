import L from "leaflet";

import { RISK_COLORS } from "../domain/format";
import type { RiskLevel } from "../domain/types";

export interface HeatPoint {
  lat: number;
  lon: number;
  risk: RiskLevel;
}

/**
 * Canvas risk field for the corridor. One draw per slider frame, scheduled on
 * requestAnimationFrame. The grid itself is fetched once by the caller.
 */
export class CorridorHeat extends L.Layer {
  private frames: HeatPoint[][];
  private hour: number;
  private mapRef: L.Map | null = null;
  private canvas: HTMLCanvasElement | null = null;
  private ctx: CanvasRenderingContext2D | null = null;
  private scheduled = 0;

  constructor(frames: HeatPoint[][], hour: number) {
    super();
    this.frames = frames;
    this.hour = hour;
  }

  override onAdd(map: L.Map): this {
    this.mapRef = map;
    if (!map.getPane("corridor")) {
      const pane = map.createPane("corridor");
      pane.style.zIndex = "350";
      pane.style.pointerEvents = "none";
    }
    const canvas = L.DomUtil.create("canvas", "corridor-heat") as HTMLCanvasElement;
    canvas.style.pointerEvents = "none";
    map.getPane("corridor")?.appendChild(canvas);
    this.canvas = canvas;
    map.on("move zoom resize", this.reset, this);
    this.reset();
    return this;
  }

  override onRemove(map: L.Map): this {
    map.off("move zoom resize", this.reset, this);
    if (this.scheduled) cancelAnimationFrame(this.scheduled);
    this.scheduled = 0;
    this.canvas?.remove();
    this.canvas = null;
    this.ctx = null;
    this.mapRef = null;
    return this;
  }

  setHour(hour: number): void {
    this.hour = hour;
    if (this.scheduled) return;
    this.scheduled = requestAnimationFrame(() => {
      this.scheduled = 0;
      this.draw();
    });
  }

  private reset = (): void => {
    const map = this.mapRef;
    const canvas = this.canvas;
    if (!map || !canvas) return;
    const size = map.getSize();
    const topLeft = map.containerPointToLayerPoint([0, 0]);
    L.DomUtil.setPosition(canvas, topLeft);
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.round(size.x * ratio));
    canvas.height = Math.max(1, Math.round(size.y * ratio));
    canvas.style.width = `${size.x}px`;
    canvas.style.height = `${size.y}px`;
    const ctx = canvas.getContext("2d");
    this.ctx = ctx;
    if (ctx) ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    this.draw();
  };

  private draw(): void {
    const map = this.mapRef;
    const ctx = this.ctx;
    if (!map || !ctx || !this.canvas) return;
    const size = map.getSize();
    ctx.clearRect(0, 0, size.x, size.y);
    const frame = this.frames[this.hour] ?? [];
    const zoom = map.getZoom();
    const radius = zoom < 6 ? 52 : zoom < 8 ? 70 : 88;
    const centerAlpha: Record<RiskLevel, number> = {
      low: 0.38,
      moderate: 0.62,
      high: 0.74,
      severe: 0.82,
      no_travel: 0.9,
    };
    for (const point of frame) {
      const projected = map.latLngToContainerPoint([point.lat, point.lon]);
      const gradient = ctx.createRadialGradient(
        projected.x,
        projected.y,
        0,
        projected.x,
        projected.y,
        radius,
      );
      const color = RISK_COLORS[point.risk];
      gradient.addColorStop(0, hexAlpha(color, centerAlpha[point.risk]));
      gradient.addColorStop(0.55, hexAlpha(color, centerAlpha[point.risk] * 0.45));
      gradient.addColorStop(1, hexAlpha(color, 0));
      ctx.fillStyle = gradient;
      ctx.beginPath();
      ctx.arc(projected.x, projected.y, radius, 0, Math.PI * 2);
      ctx.fill();
    }
  }
}

function hexAlpha(hex: string, alpha: number): string {
  const value = hex.replace("#", "");
  const red = Number.parseInt(value.slice(0, 2), 16);
  const green = Number.parseInt(value.slice(2, 4), 16);
  const blue = Number.parseInt(value.slice(4, 6), 16);
  return `rgba(${red}, ${green}, ${blue}, ${alpha})`;
}
