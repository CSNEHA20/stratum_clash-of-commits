"use client";

import React, { createContext, useContext, useState } from "react";

interface SnapshotContextValue {
  snapshotId: string;
  setSnapshotId: (id: string) => void;
}

const SnapshotContext = createContext<SnapshotContextValue>({
  snapshotId: "real-v2",
  setSnapshotId: () => {},
});

export function SnapshotProvider({ children }: { children: React.ReactNode }) {
  const [snapshotId, setSnapshotId] = useState<string>("real-v2");
  return (
    <SnapshotContext.Provider value={{ snapshotId, setSnapshotId }}>
      {children}
    </SnapshotContext.Provider>
  );
}

export function useSnapshot() {
  return useContext(SnapshotContext);
}
