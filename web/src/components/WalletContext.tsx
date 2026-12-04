"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { BrowserProvider, formatEther, isAddress, parseEther } from "ethers";

export const SEPOLIA_CHAIN_ID = 11155111;
export const SEPOLIA_CHAIN_HEX = "0xaa36a7";
export const SEPOLIA_EXPLORER_TX = "https://sepolia.etherscan.io/tx/";

interface EthereumProvider {
  isMetaMask?: boolean;
  request: (args: { method: string; params?: unknown[] }) => Promise<unknown>;
  on?: (event: string, listener: (...args: unknown[]) => void) => void;
  removeListener?: (event: string, listener: (...args: unknown[]) => void) => void;
}

declare global {
  interface Window {
    ethereum?: EthereumProvider;
  }
}

export interface SendTxOutcome {
  status: "confirmed" | "rejected" | "failed";
  txHash?: string;
  error?: string;
}

interface WalletContextValue {
  hasMetaMask: boolean;
  address: string | null;
  chainId: number | null;
  isSepolia: boolean;
  balanceEth: string | null;
  connecting: boolean;
  error: string | null;
  connect: () => Promise<void>;
  disconnect: () => void;
  switchToSepolia: () => Promise<boolean>;
  refreshBalance: () => Promise<void>;
  sendSepoliaEth: (
    toAddress: string,
    ethAmount: string,
    onPending?: (txHash: string) => void
  ) => Promise<SendTxOutcome>;
}

const WalletContext = createContext<WalletContextValue>({
  hasMetaMask: false,
  address: null,
  chainId: null,
  isSepolia: false,
  balanceEth: null,
  connecting: false,
  error: null,
  connect: async () => {},
  disconnect: () => {},
  switchToSepolia: async () => false,
  refreshBalance: async () => {},
  sendSepoliaEth: async () => ({ status: "failed", error: "Wallet provider not initialized" }),
});

export function WalletProvider({ children }: { children: React.ReactNode }) {
  const [hasMetaMask, setHasMetaMask] = useState(false);
  const [address, setAddress] = useState<string | null>(null);
  const [chainId, setChainId] = useState<number | null>(null);
  const [balanceEth, setBalanceEth] = useState<string | null>(null);
  const [connecting, setConnecting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isSepolia = chainId === SEPOLIA_CHAIN_ID;

  const loadAccountState = useCallback(async (acct: string | null) => {
    if (!acct || typeof window === "undefined" || !window.ethereum) {
      setBalanceEth(null);
      return;
    }
    try {
      const provider = new BrowserProvider(window.ethereum);
      const net = await provider.getNetwork();
      setChainId(Number(net.chainId));
      const bal = await provider.getBalance(acct);
      const formatted = Number(formatEther(bal)).toFixed(5);
      setBalanceEth(formatted);
    } catch {
      setBalanceEth(null);
    }
  }, []);

  const refreshBalance = useCallback(async () => {
    await loadAccountState(address);
  }, [address, loadAccountState]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const eth = window.ethereum;
    setHasMetaMask(Boolean(eth));
    if (!eth) return;

    const handleAccountsChanged = (accounts: unknown) => {
      const list = Array.isArray(accounts) ? accounts : [];
      const next = typeof list[0] === "string" ? list[0] : null;
      setAddress(next);
      if (next) {
        loadAccountState(next);
      } else {
        setBalanceEth(null);
      }
    };

    const handleChainChanged = (hexId: unknown) => {
      const parsed = typeof hexId === "string" ? parseInt(hexId, 16) : Number(hexId);
      if (!Number.isNaN(parsed)) {
        setChainId(parsed);
      }
      if (address) {
        loadAccountState(address);
      }
    };

    eth.on?.("accountsChanged", handleAccountsChanged);
    eth.on?.("chainChanged", handleChainChanged);
    return () => {
      eth.removeListener?.("accountsChanged", handleAccountsChanged);
      eth.removeListener?.("chainChanged", handleChainChanged);
    };
  }, [address, loadAccountState]);

  const switchToSepolia = useCallback(async (): Promise<boolean> => {
    if (typeof window === "undefined" || !window.ethereum) {
      setError("MetaMask is not detected in this browser.");
      return false;
    }
    setError(null);
    try {
      await window.ethereum.request({
        method: "wallet_switchEthereumChain",
        params: [{ chainId: SEPOLIA_CHAIN_HEX }],
      });
      setChainId(SEPOLIA_CHAIN_ID);
      if (address) await loadAccountState(address);
      return true;
    } catch (err: unknown) {
      const e = err as { code?: number; message?: string };
      if (e?.code === 4902) {
        try {
          await window.ethereum.request({
            method: "wallet_addEthereumChain",
            params: [
              {
                chainId: SEPOLIA_CHAIN_HEX,
                chainName: "Ethereum Sepolia",
                nativeCurrency: { name: "Sepolia ETH", symbol: "SepoliaETH", decimals: 18 },
                rpcUrls: ["https://ethereum-sepolia-rpc.publicnode.com"],
                blockExplorerUrls: ["https://sepolia.etherscan.io"],
              },
            ],
          });
          setChainId(SEPOLIA_CHAIN_ID);
          if (address) await loadAccountState(address);
          return true;
        } catch (addErr: unknown) {
          setError((addErr as { message?: string })?.message || "Failed to add Sepolia network.");
          return false;
        }
      }
      setError(e?.message || "Failed to switch to Ethereum Sepolia.");
      return false;
    }
  }, [address, loadAccountState]);

  const connect = useCallback(async () => {
    if (typeof window === "undefined" || !window.ethereum) {
      setError("MetaMask extension not found. Please install MetaMask to connect.");
      return;
    }
    setConnecting(true);
    setError(null);
    try {
      const accounts = (await window.ethereum.request({
        method: "eth_requestAccounts",
      })) as string[];
      const acct = accounts?.[0] || null;
      setAddress(acct);
      if (acct) {
        await loadAccountState(acct);
      }
    } catch (err: unknown) {
      const e = err as { code?: number; message?: string };
      if (e?.code === 4001) {
        setError("Wallet connection request was rejected in MetaMask.");
      } else {
        setError(e?.message || "Failed to connect MetaMask.");
      }
    } finally {
      setConnecting(false);
    }
  }, [loadAccountState]);

  const disconnect = useCallback(() => {
    setAddress(null);
    setBalanceEth(null);
    setError(null);
  }, []);

  const sendSepoliaEth = useCallback(
    async (
      toAddress: string,
      ethAmount: string,
      onPending?: (txHash: string) => void
    ): Promise<SendTxOutcome> => {
      if (typeof window === "undefined" || !window.ethereum) {
        return { status: "failed", error: "MetaMask is not installed." };
      }
      if (!address) {
        return { status: "failed", error: "Connect MetaMask before sending a transaction." };
      }
      if (!isAddress(toAddress.trim())) {
        return { status: "failed", error: "Invalid Ethereum recipient address." };
      }
      const amtNum = Number(ethAmount);
      if (!Number.isFinite(amtNum) || amtNum <= 0) {
        return { status: "failed", error: "Enter a positive Sepolia ETH amount." };
      }

      // Strictly enforce Ethereum Sepolia (Chain ID 11155111)
      const provider = new BrowserProvider(window.ethereum);
      const net = await provider.getNetwork();
      if (Number(net.chainId) !== SEPOLIA_CHAIN_ID) {
        const switched = await switchToSepolia();
        if (!switched) {
          return {
            status: "failed",
            error: "Transfers are strictly restricted to Ethereum Sepolia (Chain ID 11155111).",
          };
        }
      }

      try {
        const freshProvider = new BrowserProvider(window.ethereum);
        const freshNet = await freshProvider.getNetwork();
        if (Number(freshNet.chainId) !== SEPOLIA_CHAIN_ID) {
          return {
            status: "failed",
            error: `Wrong network (${Number(freshNet.chainId)}). Switch MetaMask to Ethereum Sepolia (11155111).`,
          };
        }
        const signer = await freshProvider.getSigner();
        const tx = await signer.sendTransaction({
          to: toAddress.trim(),
          value: parseEther(ethAmount.trim()),
        });
        onPending?.(tx.hash);
        const receipt = await tx.wait();
        await loadAccountState(address);
        if (receipt && receipt.status === 1) {
          return { status: "confirmed", txHash: tx.hash };
        }
        return { status: "failed", txHash: tx.hash, error: "Transaction reverted on Sepolia." };
      } catch (err: unknown) {
        const e = err as { code?: string | number; message?: string; shortMessage?: string };
        if (e?.code === 4001 || e?.code === "ACTION_REJECTED") {
          return { status: "rejected", error: "Transaction rejected by user in MetaMask." };
        }
        return {
          status: "failed",
          error: e?.shortMessage || e?.message || "Sepolia transaction failed.",
        };
      }
    },
    [address, loadAccountState, switchToSepolia]
  );

  return (
    <WalletContext.Provider
      value={{
        hasMetaMask,
        address,
        chainId,
        isSepolia,
        balanceEth,
        connecting,
        error,
        connect,
        disconnect,
        switchToSepolia,
        refreshBalance,
        sendSepoliaEth,
      }}
    >
      {children}
    </WalletContext.Provider>
  );
}

export function useWallet() {
  return useContext(WalletContext);
}
