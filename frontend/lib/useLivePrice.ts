"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Real-time last price straight from Binance's public websocket (no backend,
 * no auth — works on localhost). Uses the @miniTicker stream (~1 update/sec).
 * Returns null until the first tick. Reconnects if the socket drops.
 */
export function useLivePrice(symbol: string | null): number | null {
  const [price, setPrice] = useState<number | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    if (!symbol) return;
    setPrice(null);
    const stream = symbol.replace("/", "").toLowerCase(); // BTC/USDT -> btcusdt
    let closed = false;
    let retry: ReturnType<typeof setTimeout> | null = null;

    const connect = () => {
      const ws = new WebSocket(`wss://stream.binance.com:9443/ws/${stream}@miniTicker`);
      wsRef.current = ws;
      ws.onmessage = (e) => {
        try {
          const d = JSON.parse(e.data);
          if (d.c) setPrice(parseFloat(d.c)); // 'c' = last/close price
        } catch {
          /* ignore */
        }
      };
      ws.onclose = () => {
        if (!closed) retry = setTimeout(connect, 2000); // reconnect
      };
      ws.onerror = () => ws.close();
    };
    connect();

    return () => {
      closed = true;
      if (retry) clearTimeout(retry);
      wsRef.current?.close();
    };
  }, [symbol]);

  return price;
}
