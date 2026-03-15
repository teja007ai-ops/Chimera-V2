import React, { useState, useEffect } from 'react';
import apiClient from '../api/apiClient';
import { Trash2, RotateCcw, ShieldAlert, ArchiveX } from 'lucide-react';

export default function ModelRegistryTable() {
  const [models, setModels] = useState([]);
  const [showRecycleBin, setShowRecycleBin] = useState(false);
  
  // 1. Fetch Models
  const fetchModels = async () => {
    try {
      const response = await apiClient.get('/api/models');
      setModels(response.data);
    } catch (error) {
      console.error("Error fetching models:", error);
    }
  };

  useEffect(() => {
    fetchModels();
  }, []);

  // 2. The Action Handlers
  const handleSoftDelete = async (jobId) => {
    await apiClient.post(`/jobs/${jobId}/soft-delete`);
    fetchModels(); // Instantly refresh the table
  };

  const handleRestore = async (jobId) => {
    await apiClient.post(`/jobs/${jobId}/restore`);
    fetchModels(); 
  };

  const handleHardDelete = async (jobId) => {
    if(window.confirm("Are you sure? This will permanently erase the model from the database.")) {
      await apiClient.delete(`/jobs/${jobId}/permanent`);
      fetchModels();
    }
  };

  // 3. Filter the models based on the toggle state
  const displayedModels = models.filter(m => showRecycleBin ? m.is_deleted === 1 : m.is_deleted === 0);

  return (
    <div className="bg-white rounded-xl shadow-sm border border-gray-200 p-6">
      
      {/* Header & Toggle */}
      <div className="flex justify-between items-center mb-4">
        <h2 className="text-xl font-bold text-gray-800">
          {showRecycleBin ? "Recycle Bin" : "Model Registry"}
        </h2>
        <button 
          onClick={() => setShowRecycleBin(!showRecycleBin)}
          className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
            showRecycleBin ? "bg-indigo-100 text-indigo-700" : "bg-gray-100 text-gray-600 hover:bg-gray-200"
          }`}
        >
          {showRecycleBin ? "View Active Models" : "View Recycle Bin"}
        </button>
      </div>

        {/* The Table */}
      <table className="w-full text-left border-collapse">
        <thead>
          <tr className="border-b border-gray-200 text-sm text-gray-500">
            <th className="py-3 px-4 font-medium">Model ID</th>
            <th className="py-3 px-4 font-medium">Dataset</th>
            <th className="py-3 px-4 font-medium">Recall</th>
            <th className="py-3 px-4 font-medium">F1-Score</th>
            <th className="py-3 px-4 font-medium">Date</th>
            <th className="py-3 px-4 font-medium">Status</th>
            <th className="py-3 px-4 font-medium text-right">Actions</th>
          </tr>
        </thead>
        <tbody>
          {displayedModels.map((model) => (
            <tr key={model.id} className="border-b border-gray-100 hover:bg-gray-50">
              <td className="py-3 px-4 font-mono text-sm text-gray-900">{model.id}</td>
              <td className="py-3 px-4 text-sm text-gray-600">{model.dataset_type}</td>
              <td className="py-3 px-4 text-sm font-semibold text-indigo-600">
                {model.recall ? `${(model.recall * 100).toFixed(1)}%` : 'N/A'}
              </td>
              <td className="py-3 px-4 text-sm text-gray-600">
                {model.f1_score ? model.f1_score.toFixed(3) : 'N/A'}
              </td>
              <td className="py-3 px-4 text-sm text-gray-600">
                {new Date(model.created_at).toLocaleDateString()}
              </td>
              <td className="py-3 px-4 text-sm">
                <span className={`inline-flex items-center gap-1.5 py-1 px-2 rounded-md text-xs font-medium ${
                  model.status === 'Active' 
                    ? 'bg-green-50 text-green-700' 
                    : 'bg-gray-50 text-gray-700'
                }`}>
                  {model.status || 'Archived'}
                </span>
              </td>
              <td className="py-3 px-4 flex justify-end gap-2">
                
                {/* Conditional Action Buttons */}
                {!showRecycleBin ? (
                  <button 
                    onClick={() => handleSoftDelete(model.id)}
                    className="p-2 text-gray-400 hover:text-red-500 hover:bg-red-50 rounded-lg transition-colors"
                    title='Move to Trash'
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                ) : (
                  <>
                    <button 
                      onClick={() => handleRestore(model.id)}
                      className="p-2 text-gray-400 hover:text-green-600 hover:bg-green-50 rounded-lg transition-colors"
                      title='Restore Model'
                    >
                      <RotateCcw className="h-4 w-4" />
                    </button>
                    <button 
                      onClick={() => handleHardDelete(model.id)}
                      className="p-2 text-gray-400 hover:text-red-700 hover:bg-red-100 rounded-lg transition-colors"
                      title='Permanent Delete'
                    >
                      <ShieldAlert className="h-4 w-4" />
                    </button>
                  </>
                )}

              </td>
            </tr>
          ))}
          {displayedModels.length === 0 && (
            <tr>
              <td colSpan="7" className="py-8 text-center text-gray-500 text-sm">
                {showRecycleBin ? "Recycle bin is empty." : "No active models found."}
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
