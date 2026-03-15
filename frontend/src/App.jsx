// src/App.jsx
import React, { useState } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';

import RiskDashboard from './components/RiskDashboard';
import Dashboard from './components/Dashboard';
import LoginPage from './pages/LoginPage';
import AcceptInvitePage from './pages/AcceptInvitePage';
import ProtectedRoute from './components/ProtectedRoute';
import useAuthStore from './store/authStore';

import './index.css';

function MainApp() {
  const [activeTab, setActiveTab] = useState('training');
  const { logout, role, orgId } = useAuthStore();

  const handleLogout = async () => {
    await logout();
    // ProtectedRoute will handle the redirect to /login
    window.location.href = '/login';
  };

  return (
    <div className="flex flex-col h-screen overflow-hidden">
      {/* Global Navigation Bar */}
      <nav className="bg-white border-b border-gray-200 px-6 py-3 flex items-center justify-between shadow-sm z-50">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 bg-indigo-600 rounded-lg flex items-center justify-center">
            <span className="text-white font-black text-xl">C</span>
          </div>
          <h1 className="text-xl font-bold bg-clip-text text-transparent bg-gradient-to-r from-indigo-600 to-blue-600">
            Chimera V2
          </h1>
        </div>

        <div className="flex bg-gray-100 p-1 rounded-xl shadow-inner">
          <button
            onClick={() => setActiveTab('training')}
            className={`px-6 py-2 rounded-lg text-sm font-bold transition-all ${
              activeTab === 'training'
                ? 'bg-white text-indigo-600 shadow-md transform scale-105'
                : 'text-gray-500 hover:text-indigo-500'
            }`}
          >
            Model Training
          </button>
          <button
            onClick={() => setActiveTab('inference')}
            className={`px-6 py-2 rounded-lg text-sm font-bold transition-all ${
              activeTab === 'inference'
                ? 'bg-white text-blue-600 shadow-md transform scale-105'
                : 'text-gray-500 hover:text-blue-500'
            }`}
          >
            Stress Test (Inference)
          </button>
        </div>

        <div className="flex items-center gap-4">
          <span className="text-xs text-gray-400 uppercase tracking-widest font-bold">
            {role ?? 'v2.0 Beta'}
          </span>
          <button
            onClick={handleLogout}
            className="text-xs font-semibold text-gray-500 hover:text-red-500 border border-gray-200 hover:border-red-300 px-3 py-1.5 rounded-lg transition-colors"
          >
            Sign Out
          </button>
        </div>
      </nav>

      {/* Main Content Area */}
      <div className="flex-1 overflow-auto bg-gray-50">
        {activeTab === 'training'
          ? <Dashboard />
          : <RiskDashboard setActiveTab={setActiveTab} />
        }
      </div>
    </div>
  );
}

function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* Public */}
        <Route path="/login" element={<LoginPage />} />
        <Route path="/accept-invite" element={<AcceptInvitePage />} />

        {/* Protected */}
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <MainApp />
            </ProtectedRoute>
          }
        />

        {/* Catch-all */}
        <Route path="*" element={<Navigate to="/login" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
