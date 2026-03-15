import React, { useState, useEffect } from 'react';
import useRiskStore from '../store/useRiskStore';
import CustomerListSidebar from './CustomerListSidebar';
import RiskGauge from './RiskGauge';
import FactorBarChart from './FactorBarChart';
import CustomerDetailTable from './CustomerDetailTable';
import { Lock } from 'lucide-react';
import apiClient from '../api/apiClient';

export function useJobProgress(jobId) {
  const [progressData, setProgressData] = useState({
    status: 'initializing',
    progress: 0,
    processed: 0,
    total: 0
  });

  useEffect(() => {
    if (!jobId) return;

    // 1. Initialize the one-way SSE connection
    const API_BASE = import.meta.env.VITE_API_URL || import.meta.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000';
    const eventSource = new EventSource(`${API_BASE}/api/jobs/${jobId}/stream`);

    // 2. Listen for the messages broadcast from Uvicorn
    eventSource.onmessage = (event) => {
      try {
        const parsedData = JSON.parse(event.data);
        setProgressData(parsedData);

        // 3. Kill the connection immediately if the job is finished or failed
        if (parsedData.status === 'completed' || parsedData.status === 'failed') {
          eventSource.close();
        }
      } catch (error) {
        console.error("Failed to parse SSE payload:", error);
      }
    };

    // 4. Handle server disconnects gracefully
    eventSource.onerror = (error) => {
      console.error("SSE connection lost. EventSource will attempt to reconnect.", error);
    };

    // 5. The absolute most critical line: The React Cleanup Function
    return () => {
      eventSource.close();
    };
  }, [jobId]);

  return progressData;
}

const RiskDashboard = ({ setActiveTab }) => {
  const { batchData, setBatchData, clearData, selectedCustomer, currentExplanation, currentSummary } = useRiskStore();
  const [isExporting, setIsExporting] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isProcessingCSV, setIsProcessingCSV] = useState(false);
  
  // NEW: Model Context State
  const [activeModels, setActiveModels] = useState([]);
  const [selectedModelContext, setSelectedModelContext] = useState("");

  // Fetch the latest data on dashboard mount so we survive page refreshes
  useEffect(() => {
    // Only fetch if the store currently has the dummy data (or is empty)
    if (batchData.length === 0 || batchData.length === 7804 || batchData.length === 7043) {
        console.log("Dashboard mounted. Fetching latest backend state...");
        
        apiClient.get('/api/jobs/latest/results')
            .then(res => {
                const data = res.data;
                if (data.results && data.results.length > 0) {
                    setBatchData(data.results);
                    console.log(`Rehydrated ${data.results.length} records from SQLite.`);
                }
            })
            .catch(err => console.log("Starting with default state:", err.message));
    }
  }, [batchData.length, setBatchData]);

  // Separate tracking for the two background pipelines
  const [uploadJobId, setUploadJobId] = useState(null);
  const [exportJobId, setExportJobId] = useState(null);

  const uploadProgressData = useJobProgress(uploadJobId);
  const exportProgressData = useJobProgress(exportJobId);

  const [isBatchExporting, setIsBatchExporting] = useState(false);
  const [batchProgress, setBatchProgress] = useState('');
  const [exportOffset, setExportOffset] = useState(0);
  const EXPORT_CHUNK_SIZE = 50;

  // NEW: Fetch active models on mount
  useEffect(() => {
    const fetchModels = async () => {
      try {
        const response = await apiClient.get('/api/models');
        const data = response.data;
        // Assuming the response is an array of models
        const champions = data.filter(m => m.status === 'Active' && m.is_deleted === 0);
        setActiveModels(champions);
        if (champions.length > 0) {
          setSelectedModelContext(champions[0].dataset_type);
        }
      } catch (err) {
        console.error("Failed to fetch models for dashboard:", err);
      }
    };
    fetchModels();
  }, []);

  const handleFileUpload = async (event) => {
      const file = event.target.files[0];
      if (!file) return;

      setIsUploading(true);
      const formData = new FormData();
      formData.append("file", file);
      formData.append("dataset_name", selectedModelContext);

      try {
          const response = await apiClient.post('/api/jobs/upload', formData, {
              headers: { 'Content-Type': 'multipart/form-data' }
          });

          const result = response.data;

          // File secured on disk. Now track the background inference daemon.
          setUploadJobId(result.job_id);
          setIsProcessingCSV(true);
          setIsUploading(false); // Network transfer done
          
      } catch (error) {
          console.error("Upload Error:", error);
          const errorDetail = error.response?.data?.detail || "A network error occurred during upload.";
          alert(`Upload Failed: ${errorDetail}`);
          setIsUploading(false);
      } finally {
          event.target.value = null; 
      }
  };

  // Cleanup: When the user leaves this dashboard, nuke the memory.
  // Holding 50,000 rows in the background is how you crash a browser.
  useEffect(() => {
    //return () => clearData();
  }, [clearData]);

  const handleExportPDF = async () => {
      if (!selectedCustomer) return;

      setIsExporting(true);
      // 1. Gather the exact state currently visible on the dashboard
      const exportPayload = {
          customer_id: selectedCustomer.CustomerID,
          churn_prob: selectedCustomer.Churn_Risk_Probability ? Math.round(Number(selectedCustomer.Churn_Risk_Probability)) : 0,
          executive_summary: currentSummary,
          factors: currentExplanation
      };

      try {
          // 2. Fire the request
          const response = await apiClient.post('/api/export_pdf', exportPayload, {
              responseType: 'blob'
          });

          // 3. Get the Blob
          const blob = response.data;

          // 4. Create a temporary memory URL for the binary data
          const blobUrl = window.URL.createObjectURL(blob);

          // 5. Create a hidden anchor tag to force the download
          const downloadLink = document.createElement('a');
          downloadLink.href = blobUrl;
          downloadLink.download = `Risk_Report_${exportPayload.customer_id}.pdf`;
          
          // Append, click, and immediately clean up the DOM
          document.body.appendChild(downloadLink);
          downloadLink.click();
          downloadLink.remove();

          // 6. Memory Cleanup: Destroy the URL so we don't leak memory on multiple clicks
          window.URL.revokeObjectURL(blobUrl);

      } catch (error) {
          console.error("PDF Export Pipeline Failed:", error);
          alert("Failed to generate PDF. Check the console.");
      } finally {
          setIsExporting(false);
      }
  };

  // 1. WATCHER: PDF Batch Export Progress
  useEffect(() => {
    if (!exportJobId || !exportProgressData) return;
    
    if (exportProgressData.status === 'completed') {
        const downloadBatch = async () => {
            setIsBatchExporting(false);
            setBatchProgress('');
            setExportOffset(prev => prev + EXPORT_CHUNK_SIZE);
            const currentJobId = exportJobId; // Capture before nullifying
            setExportJobId(null);
            
            try {
                const response = await apiClient.get(`/api/download_pdf/${currentJobId}`, { responseType: 'blob' });
                const url = window.URL.createObjectURL(new Blob([response.data]));
                const link = document.createElement('a');
                link.href = url;
                link.setAttribute('download', `Batch_Report_${currentJobId}.pdf`);
                document.body.appendChild(link);
                link.click();
                link.remove();
                window.URL.revokeObjectURL(url);
            } catch (err) {
                console.error("Failed to download batch PDF:", err);
            }
        };
        downloadBatch();
    } else if (exportProgressData.status === 'failed') {
        setIsBatchExporting(false);
        setBatchProgress('');
        setExportJobId(null);
        alert(`Export failed: ${exportProgressData.progress}`);
    } else {
        setBatchProgress(`${exportProgressData.progress}% (${exportProgressData.processed || 0}/${exportProgressData.total || 0})`);
    }
  }, [exportProgressData, exportJobId]);

  // 2. WATCHER: CSV Upload & Inference Progress
  useEffect(() => {
    if (!uploadJobId || !uploadProgressData) return;

    if (uploadProgressData.status === 'completed') {
        setIsProcessingCSV(false);
        setUploadJobId(null);
        
        console.log("Backend processing complete. Hydrating in chunks...");
        
        const fetchAllChunks = async (jobId, limit = 1000, currentOffset = 0, accumulated = []) => {
            try {
                const response = await apiClient.get(`/api/jobs/${jobId}/results`, {
                    params: { limit, offset: currentOffset }
                });
                const data = response.data;
                
                const newAccumulated = [...accumulated, ...data.results];
                
                // Update the UI immediately with whatever we have so far (progressive rendering)
                setBatchData(newAccumulated);
                
                if (currentOffset + limit < data.total) {
                    // Fetch the next chunk
                    await fetchAllChunks(jobId, limit, currentOffset + limit, newAccumulated);
                } else {
                    console.log("Dashboard fully hydrated with all records.");
                }
            } catch (err) {
                console.error("Hydration chunk failed:", err);
            }
        };

        // Kick off the chunked loading
        fetchAllChunks(uploadJobId);

    } else if (uploadProgressData.status === 'failed') {
        setIsProcessingCSV(false);
        setUploadJobId(null);
        alert(`Processing Failed: ${uploadProgressData.progress}`);
    }
  }, [uploadProgressData, uploadJobId, setBatchData]);


  const handleBatchExport = async () => {
      // 1. Get the pool of valid targets and SORT them (highest risk first)
      const allHighRisk = batchData
          .filter(customer => {
              try {
                  return Number(customer.Churn_Risk_Probability) >= 50;
              } catch { return false; }
          })
          .sort((a, b) => Number(b.Churn_Risk_Probability) - Number(a.Churn_Risk_Probability));

      // 2. Check if we've already exported everyone
      if (exportOffset >= allHighRisk.length) {
          alert("All high-risk customers have been exported!");
          setExportOffset(0); // Reset for next time
          return;
      }

      // 3. Slice dynamically based on the current offset
      const highRiskPayload = allHighRisk
          .slice(exportOffset, exportOffset + EXPORT_CHUNK_SIZE)
          .map(customer => ({
              CustomerID: customer.CustomerID,
              Churn_Risk_Probability: customer.Churn_Risk_Probability,
              ...customer  // Pass full row for SHAP processing
          }));

      if (highRiskPayload.length === 0) {
          alert("No high-risk customers found to export.");
          return;
      }

      const chunkStart = exportOffset + 1;
      const chunkEnd = Math.min(exportOffset + EXPORT_CHUNK_SIZE, allHighRisk.length);
      setIsBatchExporting(true);
      setBatchProgress(`Exporting customers ${chunkStart}–${chunkEnd} of ${allHighRisk.length}...`);

      try {
          // 4. Start the Background Job — returns instantly with a job_id
          const initResponse = await apiClient.post('/api/export_batch_pdf', highRiskPayload);
          
          const { job_id } = initResponse.data;
          console.log(`Batch job started with ID: ${job_id}`);

          setExportJobId(job_id);

      } catch (error) {
          console.error("Batch Export Initialization Failed:", error);
          setIsBatchExporting(false);
          setBatchProgress('');
          setActiveJobId(null);
          alert("Failed to start batch export. Check console.");
      }
  };

  return (
    <div className="flex h-screen w-full bg-gray-100 overflow-hidden font-sans">
      
      {/* LEFT: The Virtualized Sidebar */}
      <div className="h-full flex-shrink-0 z-10 shadow-lg">
        <CustomerListSidebar />
      </div>

      {/* RIGHT: Main Content Area */}
      <div className="flex-1 flex flex-col h-full overflow-y-auto">
        
        {/* Top Header / Action Bar */}
        <div className="flex justify-between items-center p-6 bg-white border-b border-gray-200 shadow-sm">
          <div>
            <h1 className="text-2xl font-black text-gray-900">Batch Risk Analysis</h1>
            <p className="text-sm text-gray-500 font-medium">
              Active Session: {batchData.length} entities processed
            </p>
          </div>
          
          <div className="flex gap-3 items-center">
            {/* NEW: Model Context Selector */}
            <div className="flex flex-col">
              <span className="text-[10px] font-bold text-gray-400 uppercase tracking-widest mb-1 ml-1">Target Model Context</span>
              <select 
                value={selectedModelContext}
                onChange={(e) => setSelectedModelContext(e.target.value)}
                className="bg-gray-50 border border-gray-200 text-gray-900 text-sm rounded-lg focus:ring-blue-500 focus:border-blue-500 block w-48 p-2 font-semibold"
              >
                {activeModels.length === 0 ? (
                  <option value="NONE">No Models Trained</option>
                ) : (
                  activeModels.map(model => (
                    <option key={model.id} value={model.dataset_type}>
                      {model.dataset_type}
                    </option>
                  ))
                )}
              </select>
            </div>

            {/* CSV File Upload Zone - LOCKED if no models exist */}
            {activeModels.length === 0 ? (
              <div className="flex items-center px-4 py-2 bg-red-50 border border-red-200 rounded-lg group cursor-not-allowed">
                <Lock className="h-4 w-4 text-red-400 mr-2" />
                <span className="text-sm font-bold text-red-600">Locked: Train Model First</span>
                <button 
                  onClick={() => setActiveTab('training')}
                  className="ml-3 text-[10px] bg-red-600 text-white px-2 py-1 rounded uppercase hover:bg-red-700 transition-colors"
                >
                  Go to Training
                </button>
              </div>
            ) : (
              <div className="relative overflow-hidden inline-block group">
                <input 
                  type="file" 
                  accept=".csv"
                  onChange={handleFileUpload}
                  disabled={isUploading}
                  className="absolute inset-0 w-full h-full opacity-0 cursor-pointer z-10"
                  title="Upload Customer Data CSV"
                />
                <button 
                  disabled={isUploading}
                  className={`px-6 py-2 bg-emerald-600 hover:bg-emerald-700 text-white font-bold rounded-md shadow transition-colors pointer-events-none relative z-0 ${
                      isUploading ? 'opacity-50 cursor-not-allowed' : ''
                  }`}
                >
                    {isUploading ? 'Scoring CSV...' : 'Upload Data CSV'}
                </button>
              </div>
            )}

            {/* Single customer export */}
            <button 
              onClick={handleExportPDF}
              disabled={!selectedCustomer || isExporting}
              className={`px-6 py-2 bg-blue-600 hover:bg-blue-700 text-white font-bold rounded-md shadow transition-colors ${
                (!selectedCustomer || isExporting) ? 'opacity-50 cursor-not-allowed' : ''
              }`}
            >
              {isExporting ? 'Exporting...' : 'Export PDF Report'}
            </button>

            {/* Batch export all high-risk */}
            <button 
              onClick={handleBatchExport}
              disabled={!batchData.length || isBatchExporting}
              className={`px-6 py-2 bg-red-600 hover:bg-red-700 text-white font-bold rounded-md shadow transition-colors ${
                (!batchData.length || isBatchExporting) ? 'opacity-50 cursor-not-allowed' : ''
              }`}
            >
              {isBatchExporting ? (batchProgress || 'Processing Batch...') : 'Export All High-Risk'}
            </button>
          </div>

        {/* Real-time CSV Stress Test Progress Bar */}
        {isProcessingCSV && uploadProgressData && (
            <div className="mx-8 mt-6 mb-2">
                <div className="flex justify-between items-center text-sm font-bold text-gray-700 mb-2">
                    <span>⚡ Processing {uploadProgressData.total ? uploadProgressData.total.toLocaleString() : 'Batch'} Records...</span>
                    <span>{uploadProgressData.progress || 0}% ({uploadProgressData.processed || 0} / {uploadProgressData.total || 0})</span>
                </div>
                <div className="w-full bg-gray-200 rounded-full h-4 shadow-inner overflow-hidden">
                    <div 
                        className="bg-emerald-500 h-4 rounded-full transition-all duration-300 ease-out"
                        style={{ width: `${uploadProgressData.progress || 0}%` }}
                    ></div>
                </div>
            </div>
        )}
        </div>

        {/* Real-time Progress Banner */}
        {isBatchExporting && (
            <div style={{
                backgroundColor: '#e3f2fd',
                border: '1px solid #2196f3',
                padding: '16px',
                borderRadius: '8px',
                margin: '0 32px',
                marginTop: '20px',
                textAlign: 'center',
                fontWeight: 'bold',
                color: '#0d47a1'
            }}>
                ⏳ Assembling Master Report... {batchProgress}
            </div>
        )}

        {/* Dashboard Grid */}
        <div className="p-8">
          <div className="dashboard-grid" style={{ maxWidth: '1280px', margin: '0 auto' }}>
            
            {/* LEFT COLUMN: The Gauge */}
            <div className="dashboard-card" style={{ minHeight: '400px', justifyContent: 'center', alignItems: 'center' }}>
              <RiskGauge />
            </div>

            {/* RIGHT COLUMN: The Insights & Drivers */}
            <div className="dashboard-card" style={{ minHeight: '400px' }}>
              <FactorBarChart />
            </div>

            {/* Full-width expansion row */}
            <div style={{ gridColumn: '1 / -1', minHeight: '250px' }}>
              <CustomerDetailTable />
            </div>

          </div>
        </div>
      </div>
    </div>
  );
};

export default RiskDashboard;
