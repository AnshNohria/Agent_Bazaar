import { useState, useCallback, useRef } from 'react';
import { ethers } from 'ethers';

const MANAGER_API = 'http://127.0.0.1:8000';
const ANVIL_CHAIN_ID = 31337;
const ANVIL_RPC = 'http://127.0.0.1:8545';

export function useWallet() {
  const [account, setAccount] = useState(null);
  const [balance, setBalance] = useState(null);
  const [managerAddress, setManagerAddress] = useState(null);
  const [managerBalance, setManagerBalance] = useState(null);
  const [transferring, setTransferring] = useState(false);
  const [lastTx, setLastTx] = useState(null);
  const providerRef = useRef(null);

  const refreshBalance = useCallback(async (addr) => {
    if (!providerRef.current || !addr) return;
    try {
      const bal = await providerRef.current.getBalance(addr);
      setBalance(ethers.formatEther(bal));
    } catch (e) {
      console.warn('Balance fetch failed:', e);
    }
  }, []);

  const refreshManagerBalance = useCallback(async (mgrAddr) => {
    if (!providerRef.current || !mgrAddr) return;
    try {
      const bal = await providerRef.current.getBalance(mgrAddr);
      setManagerBalance(ethers.formatEther(bal));
    } catch (e) {
      console.warn('Manager balance fetch failed:', e);
    }
  }, []);

  const fetchManagerInfo = useCallback(async () => {
    try {
      const resp = await fetch(`${MANAGER_API}/info`);
      if (resp.ok) {
        const data = await resp.json();
        setManagerAddress(data.manager_address);
        return data.manager_address;
      }
    } catch (e) {
      console.warn('Failed to fetch manager info:', e);
    }
    return null;
  }, []);

  const connectWallet = useCallback(async () => {
    if (typeof window.ethereum === 'undefined') {
      alert('MetaMask not found! Please install MetaMask.');
      return;
    }

    try {
      // Request account access
      const accounts = await window.ethereum.request({
        method: 'eth_requestAccounts',
      });

      // Try to switch to Anvil network
      try {
        await window.ethereum.request({
          method: 'wallet_switchEthereumChain',
          params: [{ chainId: `0x${ANVIL_CHAIN_ID.toString(16)}` }],
        });
      } catch (switchError) {
        // If Anvil network not added, add it
        if (switchError.code === 4902) {
          await window.ethereum.request({
            method: 'wallet_addEthereumChain',
            params: [{
              chainId: `0x${ANVIL_CHAIN_ID.toString(16)}`,
              chainName: 'Anvil Local',
              nativeCurrency: { name: 'ETH', symbol: 'ETH', decimals: 18 },
              rpcUrls: [ANVIL_RPC],
            }],
          });
        }
      }

      const provider = new ethers.BrowserProvider(window.ethereum);
      providerRef.current = provider;

      const addr = accounts[0];
      setAccount(addr);

      // Refresh user balance
      const bal = await provider.getBalance(addr);
      setBalance(ethers.formatEther(bal));

      // Fetch manager info
      const mgrAddr = await fetchManagerInfo();
      if (mgrAddr) {
        const mgrBal = await provider.getBalance(mgrAddr);
        setManagerBalance(ethers.formatEther(mgrBal));
      }

      // Listen for account changes
      window.ethereum.on('accountsChanged', (accs) => {
        if (accs.length === 0) {
          setAccount(null);
          setBalance(null);
        } else {
          setAccount(accs[0]);
          refreshBalance(accs[0]);
        }
      });

    } catch (e) {
      console.error('Wallet connection failed:', e);
      alert('Failed to connect wallet: ' + e.message);
    }
  }, [fetchManagerInfo, refreshBalance]);

  const transferToManager = useCallback(async (amountEth) => {
    if (!providerRef.current || !account || !managerAddress) return;

    setTransferring(true);
    setLastTx(null);

    try {
      const signer = await providerRef.current.getSigner();
      const tx = await signer.sendTransaction({
        to: managerAddress,
        value: ethers.parseEther(amountEth.toString()),
      });

      await tx.wait();
      setLastTx(tx.hash);

      // Refresh both balances
      await refreshBalance(account);
      await refreshManagerBalance(managerAddress);

    } catch (e) {
      console.error('Transfer failed:', e);
      alert('Transfer failed: ' + (e.reason || e.message));
    } finally {
      setTransferring(false);
    }
  }, [account, managerAddress, refreshBalance, refreshManagerBalance]);

  const disconnect = useCallback(() => {
    setAccount(null);
    setBalance(null);
    setLastTx(null);
    providerRef.current = null;
  }, []);

  return {
    account,
    balance,
    managerAddress,
    managerBalance,
    transferring,
    lastTx,
    connectWallet,
    transferToManager,
    disconnect,
  };
}
