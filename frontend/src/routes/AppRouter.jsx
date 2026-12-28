// src/routes/AppRouter.jsx

import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { useSelector } from 'react-redux';
import IndustrialLayout from '../layouts/IndustrialLayout';
import Login from '../pages/Login.jsx';
import TwinModulePage from '../pages/TwinModulePage.jsx';
import ThreeDAnalysis from '../pages/ThreeDAnalysis.jsx';
import { Alert, Box } from '@mui/material';


// Industrial Pages
import DisplayPage from '../pages/industrial/DisplayPage';
import GraphAnalysisPage from '../pages/industrial/GraphAnalysisPage';
import ControlPage from '../pages/industrial/ControlPage';
import RealTimeOptimizationPage from '../pages/industrial/RealTimeOptimizationPage';
import PDMPage from '../pages/industrial/PDMPage';
import TestChartsPage from '../pages/industrial/TestChartsPage';

// Lazy load pages for better performance
const Overview = React.lazy(() => import('../pages/Overview.jsx'));
const Monitoring = React.lazy(() => import('../pages/Monitoring.jsx'));
const Optimization = React.lazy(() => import('../pages/Optimization.jsx'));
const Maintenance = React.lazy(() => import('../pages/Maintenance.jsx'));
const Alarms = React.lazy(() => import('../pages/Alarms.jsx'));
const Control = React.lazy(() => import('../pages/Control.jsx'));
const Checklist = React.lazy(() => import('../pages/Checklist.jsx'));
const GraphAnalysis = React.lazy(() => import('../pages/GraphAnalysis.jsx'));
const Connection = React.lazy(() => import('../pages/Connection.jsx'));
const DataLogger = React.lazy(() => import('../pages/DataLogger.jsx'));
const CSMPage = React.lazy(() => import('../pages/CSMPage.jsx'));
const ThermovisionPage = React.lazy(() => import('../pages/ThermovisionPage.jsx'));

const AppRouter = () => {
  const { isAuthenticated } = useSelector((state) => state.auth);

  return (
    <BrowserRouter>
      <React.Suspense fallback={
        <div style={{ 
          display: 'flex', 
          justifyContent: 'center', 
          alignItems: 'center', 
          minHeight: '100vh',
          backgroundColor: '#000000',
          color: '#8BC34A'
        }}>
          <div>Loading...</div>
        </div>
      }>
        <Routes>
          {/* Public Routes */}
          <Route 
            path="/login" 
            element={isAuthenticated ? <Navigate to="/" replace /> : <Login />} 
          />

          {/* Public Dashboard Routes - No authentication required */}
          <Route
            path="/"
            element={<IndustrialLayout />}
          >
            {/* Industrial Dashboard Routes */}
            <Route index element={<ThreeDAnalysis />} />
            <Route path="dashboard" element={<ThreeDAnalysis />} />
            <Route path="display-demo" element={<Box><Alert severity="warning" sx={{mb:2}}>Legacy display simulation. Example values only — not plant observations.</Alert><DisplayPage /></Box>} />
            <Route path="test-charts" element={<TestChartsPage />} />
            <Route path="checklist" element={<Checklist />} />
            <Route path="alarms" element={<Alarms />} />
            <Route path="graph-analysis" element={<GraphAnalysisPage />} />
            <Route path="3d-analysis" element={<ThreeDAnalysis />} />
            <Route path="real-time-op" element={<TwinModulePage key="rto" module="real-time-op" Demo={RealTimeOptimizationPage} />} />
            <Route path="pdm" element={<TwinModulePage key="pdm" module="pdm" Demo={PDMPage} />} />
            <Route path="dvr" element={<TwinModulePage key="dvr" module="dvr" Demo={Monitoring} />} />
            <Route path="rul" element={<TwinModulePage key="rul" module="rul" />} />
            <Route path="reporting" element={<Overview />} />
            <Route path="connection" element={<Connection />} />
            <Route path="data-loggers" element={<DataLogger />} />
            <Route path="databases" element={<Overview />} />
            <Route path="csm" element={<CSMPage />} />
            <Route path="thermo-vision" element={<ThermovisionPage />} />
            
            {/* Public simulated control visualization; industrial commands remain protected on the backend. */}
            <Route path="control" element={<Box><Alert severity="warning" sx={{mb:2}}>Control visualization only. Example gauges are simulated; no equipment commands are available from this page.</Alert><ControlPage /></Box>} />
            
            {/* Legacy Routes */}
            <Route path="monitoring" element={<TwinModulePage key="monitoring" module="dvr" Demo={Monitoring} />} />
            <Route path="optimization" element={<TwinModulePage key="optimization" module="real-time-op" Demo={RealTimeOptimizationPage} />} />
            <Route path="maintenance" element={<TwinModulePage key="maintenance" module="pdm" Demo={PDMPage} />} />
          </Route>

          {/* Catch all - redirect to home */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </React.Suspense>
    </BrowserRouter>
  );
};

export default AppRouter;
