import React, { useState, useEffect } from 'react';
import apiClient from '../api/apiClient';
import { UploadCloud, Database, Activity, CheckCircle, AlertCircle, RefreshCw, XCircle } from 'lucide-react';
import Chatbot from './Chatbot';
import ModelRegistryTable from './ModelRegistryTable';
import PredictBatchCard from './BatchPrediction'; // IMPORT THE NEW PREDICT CARD
import useRiskStore from '../store/useRiskStore';

// --- PRE-TRAINED MODEL MODAL COMPONENT (Unchanged) ---
const PreTrainedModelModal = ({ isOpen, onClose }) => {
  const [schema, setSchema] = useState(null);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    if (isOpen) {
      setIsLoading(true);
      apiClient.get(`golden-schema`)
        .then(res => setSchema(res.data))
        .catch(err => console.error("Failed to fetch golden schema:", err))
        .finally(() => setIsLoading(false));
    }
  }, [isOpen]);

  const handleUploadClick = () => {
    onClose();
    document.getElementById('file-upload').click();
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl shadow-xl p-8 max-w-lg w-full m-4">
        <h3 className="text-2xl font-bold text-gray-900 mb-2">Golden Schema Requirements</h3>
        <p className="text-gray-600 mb-6">
          To use the pre-trained model, your CSV must include these exact column names:
        </p>
        
        {isLoading ? (
          <div className="flex justify-center p-8"><Activity className="animate-spin text-indigo-600" /></div>
        ) : (
          <div className="space-y-4">
            <div>
              <h4 className="font-semibold text-gray-800 border-b pb-2 mb-2">Numeric Features</h4>
              <div className="flex flex-wrap gap-2">
                {schema?.numeric?.map(f => (
                  <span key={f} className="bg-blue-50 text-blue-700 px-2 py-1 rounded-md text-sm">{f}</span>
                ))}
              </div>
            </div>
            <div>
              <h4 className="font-semibold text-gray-800 border-b pb-2 mb-2">Categorical Features</h4>
              <div className="flex flex-wrap gap-2">
                {schema?.cat?.map(f => (
                  <span key={f} className="bg-purple-50 text-purple-700 px-2 py-1 rounded-md text-sm">{f}</span>
                ))}
              </div>
            </div>
            <div>
              <h4 className="font-semibold text-gray-800 border-b pb-2 mb-2">Target Variable</h4>
              <span className="bg-red-50 text-red-700 px-2 py-1 rounded-md text-sm font-bold">{schema?.target}</span>
            </div>
          </div>
        )}

        <div className="mt-8 flex justify-end gap-3">
          <button 
            onClick={onClose}
            className="px-4 py-2 text-gray-600 hover:bg-gray-100 rounded-md font-medium transition-colors"
          >
            Cancel
          </button>
          <button 
            onClick={handleUploadClick}
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white rounded-md font-medium shadow-sm transition-colors"
          >
            Upload Compliant CSV
          </button>
        </div>
      </div>
    </div>
  );
};


// --- MAIN DASHBOARD COMPONENT ---
const Dashboard = () => {
  const [file, setFile] = useState(null);
  const [isTraining, setIsTraining] = useState(false);
  const [error, setError] = useState(null);
  const [targetCol, setTargetCol] = useState("Churn");
  
  // MOVED FROM COMMENTS TO ACTUAL STATE
  const [description, setDescription] = useState(""); 
  
  // State to track the active background job
  const [activeJobId, setActiveJobId] = useState(null);
  const [jobStatus, setJobStatus] = useState(null);
  
  // Modal & Refresh State
  const [showSchemaModal, setShowSchemaModal] = useState(false); 
  const [refreshKey, setRefreshKey] = useState(0); 
  // The Live Poller
  useEffect(() => {
    let interval;
    if (activeJobId) {
      interval = setInterval(async () => {
        try {
          const res = await apiClient.get(`training-status/${activeJobId}`);
          setJobStatus(res.data);
          
          if (res.data.status === 'Success' || res.data.status === 'Failed') {
            clearInterval(interval);
            setActiveJobId(null); 
            setIsTraining(false);
            if (res.data.status === 'Success') {
                setRefreshKey(prev => prev + 1); 
                setDescription(""); // Clear the description box on success
            }
          }
        } catch (e) {
          console.error("Poller error:", e);
        }
      }, 2000);
    }
    return () => clearInterval(interval);
  }, [activeJobId]);

  const handleFileChange = (e) => {
    setFile(e.target.files[0]);
    setError(null);
    setJobStatus(null);
  };

  const { tenantId } = useRiskStore();

  const handleTrainModel = async () => {
    if (!file) {
      setError("Please select a CSV file first.");
      return;
    }

    const formData = new FormData();
    formData.append("file", file);
    formData.append("tenant_id", tenantId); 
    formData.append("target", targetCol);
    formData.append("description", description);

    setIsTraining(true);
    setError(null);
    setJobStatus(null);

    try {
      const response = await apiClient.post(`train`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });
      
      setActiveJobId(response.data.job_id);
      setJobStatus({ status: 'Processing', message: 'Analyzing data and training models...' });
      
    } catch (err) {
      setIsTraining(false);
      const errorDetail = err.response?.data?.detail;
      setError(typeof errorDetail === 'string' ? errorDetail : "Backend rejected the file.");
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 p-8">
      <div className="max-w-7xl mx-auto space-y-8">
        
        <div>
          <h1 className="text-3xl font-bold text-gray-900">Chimera V2 Control Panel</h1>
          <p className="text-gray-500 mt-2">Upload data to train models, predict outcomes, and view your registry.</p>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-8">
          
          {/* Left Column: Tools (Stacked Train and Predict cards) */}
          <div className="lg:col-span-1 flex flex-col gap-6">
            
            {/* TOOL 1: TRAIN NEW MODEL CARD */}
            <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 space-y-6">
              <h2 className="text-xl font-semibold flex items-center gap-2">
                <UploadCloud className="text-indigo-600" /> Train New Model
              </h2>
              
              <div className="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center hover:bg-gray-50 transition-colors">
                <input type="file" accept=".csv" onChange={handleFileChange} className="hidden" id="file-upload" />
                <label htmlFor="file-upload" className="cursor-pointer flex flex-col items-center">
                  <UploadCloud className="h-10 w-10 text-gray-400 mb-2" />
                  <span className="text-sm font-medium text-gray-700">{file ? file.name : "Click to browse CSV"}</span>
                </label>
              </div>
              
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Target Column Name</label>
                <input 
                  type="text" 
                  value={targetCol}
                  onChange={(e) => setTargetCol(e.target.value)}
                  placeholder="e.g., Churn, churn_risk, Label"
                  className="w-full border border-gray-300 rounded-lg px-4 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition-all"
                />
              </div>

              <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Dataset Description (For the AI)</label>
                  <input 
                      type="text" 
                      value={description}
                      onChange={(e) => setDescription(e.target.value)}
                      placeholder="e.g., Master dataset containing telecom churn metrics..."
                      className="w-full border border-gray-300 rounded-lg px-4 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 outline-none transition-all"
                  />
              </div>

              <button
                onClick={handleTrainModel}
                disabled={isTraining || !file}
                className={`w-full py-3 px-4 rounded-lg font-medium text-white transition-all ${
                  isTraining || !file ? 'bg-indigo-300 cursor-not-allowed' : 'bg-indigo-600 hover:bg-indigo-700 shadow-md'
                }`}
              >
                {isTraining ? (
                  <span className="flex items-center justify-center gap-2">
                    <Activity className="animate-spin h-5 w-5" /> Training Pipeline...
                  </span>
                ) : "Start Training"}
              </button>

              {error && (
                <div className="p-4 bg-red-50 text-red-700 rounded-lg flex items-start gap-2 text-sm border border-red-200">
                  <AlertCircle className="h-5 w-5 shrink-0" />
                  <p>{error}</p>
                </div>
              )}

              {jobStatus && jobStatus.status === 'Processing' && (
                <div className="p-4 bg-blue-50 text-blue-800 rounded-lg flex flex-col gap-2 text-sm border border-blue-200">
                  <div className="flex items-center gap-2 font-semibold">
                    <Activity className="animate-spin h-5 w-5" /> Pipeline Running
                  </div>
                  <p>{jobStatus.message}</p>
                </div>
              )}

              {jobStatus && jobStatus.status === 'Success' && (
                <div className="p-4 bg-green-50 text-green-800 rounded-lg flex flex-col gap-2 text-sm border border-green-200">
                  <div className="flex items-center gap-2 font-semibold">
                    <CheckCircle className="h-5 w-5" /> Success!
                  </div>
                  <p>{jobStatus.message}</p>
                </div>
              )}

              {jobStatus && jobStatus.status === 'Failed' && (
                <div className="p-4 bg-orange-50 text-orange-800 rounded-lg flex flex-col gap-3 text-sm border border-orange-200">
                  <div className="flex items-center gap-2 font-semibold text-orange-900">
                    <XCircle className="h-5 w-5" /> Dataset Rejected
                  </div>
                  <p className="font-medium">{jobStatus.message}</p>
                  <button 
                    onClick={() => setShowSchemaModal(true)} 
                    className="mt-2 w-full py-2 bg-white border border-orange-300 hover:bg-orange-100 text-orange-800 rounded-md font-semibold transition-colors"
                  >
                    Use Pre-Trained Model
                  </button>
                </div>
              )}
            </div>

            {/* TOOL 2: PREDICT BATCH CARD */}
            {/* Note: In PredictBatchCard.jsx, remove 'max-w-sm' from the outer div so it fits this column nicely! */}
            <PredictBatchCard />

          </div>

          {/* Right Column: Model Registry Table */}
          <div className="lg:col-span-2">
            <ModelRegistryTable key={refreshKey} />
          </div>

        </div>
      </div>

      <PreTrainedModelModal 
        isOpen={showSchemaModal} 
        onClose={() => setShowSchemaModal(false)} 
      />
      
      <Chatbot />
    </div>
  );
};

export default Dashboard;
