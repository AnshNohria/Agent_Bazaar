import { useState, useEffect, useCallback } from 'react';
import { ethers } from 'ethers';

// ABIs
import BazaarFactoryABI from '../abis/BazaarFactory.json';
import AgentRegistryABI from '../abis/AgentRegistry.json';
import AgentEscrowABI from '../abis/AgentEscrow.json';
import MockUSDCABI from '../abis/MockUSDC.json';

// Make sure you have VITE_FACTORY_ADDRESS in .env
const FACTORY_ADDRESS = import.meta.env.VITE_FACTORY_ADDRESS;

export function useBazaar() {
  const [provider, setProvider] = useState(null);
  const [signer, setSigner] = useState(null);
  const [account, setAccount] = useState('');
  
  const [contracts, setContracts] = useState({
    factory: null,
    registry: null,
    escrow: null
  });

  const [agents, setAgents] = useState([]);
  const [myJobs, setMyJobs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Load read-only data directly from Anvil on mount
  const loadReadonly = async () => {
    try {
      const _provider = new ethers.JsonRpcProvider('http://127.0.0.1:8545');
      setProvider(_provider);
      await initContracts(_provider);
    } catch (err) {
      console.error("Readonly load failed", err);
      setError("Failed to connect to Anvil locally");
    }
  };

  // Connect to Wallet (MetaMask) on user click
  const connectWallet = async () => {
    try {
      setError('');
      if (window.ethereum) {
        
        // 1. Force network switch to Local Anvil (Chain ID: 31337 / 0x7a69)
        try {
          await window.ethereum.request({
            method: 'wallet_switchEthereumChain',
            params: [{ chainId: '0x7a69' }],
          });
        } catch (switchError) {
          // 4902 config indicates the chain has not been added to MetaMask
          if (switchError.code === 4902) {
            await window.ethereum.request({
              method: 'wallet_addEthereumChain',
              params: [
                {
                  chainId: '0x7a69',
                  chainName: 'Local Anvil',
                  rpcUrls: ['http://127.0.0.1:8545'],
                  nativeCurrency: { name: 'ETH', symbol: 'ETH', decimals: 18 }
                },
              ],
            });
          } else {
            throw switchError;
          }
        }

        // 2. Request Accounts
        const _provider = new ethers.BrowserProvider(window.ethereum);
        await _provider.send("eth_requestAccounts", []);
        const _signer = await _provider.getSigner();
        const _account = await _signer.getAddress();
        
        setProvider(_provider);
        setSigner(_signer);
        setAccount(_account);
        
        // 3. Re-initialize contracts with Signer
        await initContracts(_signer);
      } else {
        setError('MetaMask is not installed. Please install it to connect.');
      }
    } catch (err) {
      console.error('Wallet connection failed:', err);
      setError(err.message || 'Failed to connect wallet');
    }
  };

  // 2. Init Contracts from Factory
  const initContracts = async (runner) => {
    try {
      if (!FACTORY_ADDRESS) throw new Error("Missing VITE_FACTORY_ADDRESS in .env");

      const factory = new ethers.Contract(FACTORY_ADDRESS, BazaarFactoryABI.abi, runner);
      
      // Resolve derived addresses
      const [registryAddr, escrowAddr] = await factory.getProtocolAddresses();
      
      const registry = new ethers.Contract(registryAddr, AgentRegistryABI.abi, runner);
      const escrow = new ethers.Contract(escrowAddr, AgentEscrowABI.abi, runner);

      setContracts({ factory, registry, escrow });
      
      // Load Data
      await loadAgents(registry);
    } catch (err) {
      console.error("Contract Init Failed:", err);
      setError("Failed to initialize contracts. Is Anvil running?");
      setLoading(false);
    }
  };

  // 3. Load Agents
  const loadAgents = async (registry) => {
    try {
      setLoading(true);
      const allAgents = await registry.findAllAgents();
      
      // Format the returned data
      const formatted = allAgents.map(a => ({
        agentAddress: a.agent,
        endpoint: a.endpoint,
        capability: a.capability,
        basePrice: ethers.formatUnits(a.basePrice.toString(), 18), // native ETH
        active: a.active,
        name: a.name,
        role: a.role
      }));
      
      setAgents(formatted);
    } catch (err) {
      console.error("Failed to load agents", err);
    } finally {
      setLoading(false);
    }
  };

  // 4. Load Jobs
  const loadJobs = async (escrowInstance = contracts.escrow) => {
    if (!escrowInstance || !account) return;
    try {
      const nextJobId = await escrowInstance.nextJobId();
      const loadedJobs = [];
      // Fetch all jobs associated with the current account
      for (let i = 0; i < Number(nextJobId); i++) {
        const job = await escrowInstance.jobs(i);
        if (job.manager.toLowerCase() === account.toLowerCase() || job.worker.toLowerCase() === account.toLowerCase()) {
          loadedJobs.push({
            jobId: job.jobId.toString(),
            manager: job.manager,
            worker: job.worker,
            amount: ethers.formatUnits(job.amount.toString(), 18),
            status: Number(job.status),
            commitHash: job.commitHash,
          });
        }
      }
      setMyJobs(loadedJobs.reverse());
    } catch (err) {
      console.error("Failed to load jobs", err);
    }
  };

  // 5. Create Job (Native ETH)
  const createJob = async (workerAddress, amountUsdc, oracleJudge) => {
    if (!signer || !contracts.escrow) throw new Error("Not connected");
    const amountWei = ethers.parseUnits(amountUsdc.toString(), 18);
    
    // Create Job
    const hashDeadline = Math.floor(Date.now() / 1000) + 3600; // 1 hour from now
    const tx = await contracts.escrow.createJob(workerAddress, amountWei, hashDeadline, oracleJudge || account, {
      value: amountWei
    });
    await tx.wait();
    
    loadJobs();
  };

  const approveAndPay = async (jobId) => {
    if (!signer || !contracts.escrow) throw new Error("Not connected");
    const tx = await contracts.escrow.approveAndPay(jobId);
    await tx.wait();
    loadJobs();
  };

  useEffect(() => {
    loadReadonly();
  }, []);

  return {
    account,
    connectWallet,
    contracts,
    agents,
    myJobs,
    loading,
    error,
    refreshAgents: () => contracts.registry && loadAgents(contracts.registry),
    loadJobs,
    createJob,
    approveAndPay
  };
}
