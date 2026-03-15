import React, { useState, useEffect } from 'react';
import apiClient from '../api/apiClient';
import { UploadCloud, CheckCircle, AlertCircle, Loader2, Download } from 'lucide-react';
export default function PredictBatchCard() {
    const [file, setFile] = useState(null);
    const [datasetName, setDatasetName] = useState("");
    
    // NEW: State to hold the dynamic list of active models
    const [activeModels, setActiveModels] = useState([]);
    
    // Task States: Idle, Processing, Completed, Failed
    const [taskId, setTaskId] = useState(null);
    const [status, setStatus] = useState("Idle"); 
    const [errorMessage, setErrorMessage] = useState("");

    // NEW: Fetch active models on component mount
    useEffect(() => {
        const fetchActiveModels = async () => {
            try {
                const response = await apiClient.get(`models`);
                // Filter the backend response to ONLY show Active, non-deleted models
                const champions = response.data.filter(
                    model => model.status === 'Active' && model.is_deleted === 0
                );
                setActiveModels(champions);
            } catch (error) {
                console.error("Failed to fetch models for dropdown:", error);
            }
        };

        fetchActiveModels();
    }, []);

    const handleFileChange = (e) => {
        setFile(e.target.files[0]);
        setStatus("Idle");
        setErrorMessage("");
    };

    const startBatchPrediction = async () => {
        if (!file || !datasetName) {
            setErrorMessage("Please select a dataset context and upload a CSV.");
            return;
        }

        const formData = new FormData();
        formData.append("file", file);
        formData.append("dataset_name", datasetName);

        setStatus("Processing");
        setErrorMessage("");

        try {
            const response = await apiClient.post(`start_batch`, formData, {
                headers: { 'Content-Type': 'multipart/form-data' }
            });
            
            setTaskId(response.data.task_id);
            
        } catch (error) {
            console.error("Batch start failed:", error);
            setStatus("Failed");
            setErrorMessage(error.response?.data?.detail || "Failed to contact backend.");
        }
    };

    // Polling Mechanism watches the background worker
    useEffect(() => {
        let intervalId;

        const checkStatus = async () => {
            if (!taskId || status !== "Processing") return;

            try {
                const response = await apiClient.get(`batch_status/${taskId}`);
                const currentStatus = response.data.status;
                
                if (currentStatus === "Completed") {
                    setStatus("Completed");
                    clearInterval(intervalId);
                } else if (currentStatus === "Failed") {
                    setStatus("Failed");
                    setErrorMessage(response.data.error_message || "The background worker crashed.");
                    clearInterval(intervalId);
                }
            } catch (error) {
                console.error("Polling error:", error);
            }
        };

        if (status === "Processing" && taskId) {
            intervalId = setInterval(checkStatus, 2000); 
        }

        return () => {
            if (intervalId) clearInterval(intervalId);
        };
    }, [taskId, status]);

    const handleDownload = async () => {
        try {
            const response = await apiClient.get(`download_batch/${taskId}`, {
                responseType: 'blob'
            });
            const url = window.URL.createObjectURL(new Blob([response.data]));
            const link = document.createElement('a');
            link.href = url;
            link.setAttribute('download', `Risk_Report_${taskId}.pdf`);
            document.body.appendChild(link);
            link.click();
            link.remove();
            window.URL.revokeObjectURL(url);
        } catch (err) {
            console.error("Download failed:", err);
        }
    };

    return (
        // REMOVED 'max-w-sm' so it perfectly matches the width of the Train card above it
        <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 flex flex-col w-full">
            <h3 className="text-xl font-semibold text-gray-800 mb-6 flex items-center gap-2">
                <UploadCloud className="text-indigo-600 h-6 w-6" />
                Predict Batch (New Data)
            </h3>

            <div className="space-y-5">
                {/* Dynamic Dataset Context Selector */}
                <div>
                    <label className="block text-sm font-medium text-gray-700 mb-1">Target Model Context</label>
                    <select 
                        className="w-full border-gray-300 rounded-lg shadow-sm focus:ring-indigo-500 focus:border-indigo-500 p-2 border text-sm"
                        value={datasetName}
                        onChange={(e) => setDatasetName(e.target.value)}
                        disabled={status === "Processing" || activeModels.length === 0}
                    >
                        <option value="">
                            {activeModels.length === 0 ? "No active models available" : "-- Select a trained dataset --"}
                        </option>
                        
                        {/* 👈 DYNAMICALLY MAP THE MODELS HERE */}
                        {activeModels.map((model) => (
                            <option key={model.id} value={model.dataset_type}>
                                {model.dataset_type} (Recall: {(model.recall * 100).toFixed(1)}%)
                            </option>
                        ))}
                    </select>
                </div>

                {/* File Upload Zone */}
                <div className="border-2 border-dashed border-gray-300 rounded-lg p-5 text-center hover:bg-gray-50 transition-colors">
                    <input 
                        type="file" 
                        accept=".csv"
                        onChange={handleFileChange}
                        disabled={status === "Processing"}
                        className="w-full text-sm text-gray-500 file:mr-4 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-sm file:font-semibold file:bg-indigo-50 file:text-indigo-700 hover:file:bg-indigo-100 cursor-pointer"
                    />
                </div>

                {/* Dynamic Status / Actions */}
                {status === "Idle" && (
                    <button 
                        onClick={startBatchPrediction}
                        disabled={!file || !datasetName}
                        className={`w-full py-3 px-4 rounded-lg font-medium text-white transition-all ${
                            !file || !datasetName ? 'bg-indigo-300 cursor-not-allowed' : 'bg-indigo-600 hover:bg-indigo-700 shadow-md'
                        }`}
                    >
                        Score Customers
                    </button>
                )}

                {status === "Processing" && (
                    <div className="flex items-center justify-center gap-2 bg-indigo-50 text-indigo-700 p-4 rounded-lg border border-indigo-200 text-sm">
                        <Loader2 className="animate-spin h-5 w-5" />
                        <span className="font-semibold">Scoring data...</span>
                    </div>
                )}

                {status === "Completed" && (
                    <div className="space-y-3">
                        <div className="flex items-center gap-2 text-emerald-800 bg-emerald-50 p-4 rounded-lg border border-emerald-200 text-sm">
                            <CheckCircle className="h-5 w-5 shrink-0" />
                            <span className="font-semibold">Scoring Complete!</span>
                        </div>
                        <button 
                            onClick={handleDownload}
                            className="w-full bg-emerald-600 hover:bg-emerald-700 text-white font-medium py-3 px-4 rounded-lg transition-colors shadow-md flex items-center justify-center gap-2 text-sm"
                        >
                            <Download className="h-5 w-5" />
                            Download Risk Report
                        </button>
                    </div>
                )}

                {status === "Failed" && (
                    <div className="flex items-start gap-2 text-red-800 bg-red-50 p-4 rounded-lg border border-red-200 text-sm">
                        <AlertCircle className="h-5 w-5 shrink-0 mt-0.5" />
                        <div className="flex flex-col">
                            <span className="font-bold">Prediction Failed</span>
                            <span className="text-xs mt-1 text-red-600">{errorMessage}</span>
                        </div>
                    </div>
                )}
            </div>
        </div>
    );
}
