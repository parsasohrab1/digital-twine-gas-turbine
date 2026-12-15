// src/routes/AppRouter.jsx

import React, { Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { useSelector } from 'react-redux';
import IndustrialLayout from '../layouts/IndustrialLayout';
import Login from '../pages/Login.jsx';
import ProtectedRoute from '../components/auth/ProtectedRoute.jsx';
import LoadingSpinner from '../components/common/LoadingSpinner';

// Lazy-load heavy pages for smaller main bundle
const DisplayPage = React.lazy(() => import('../pages/industrial/DisplayPage'));
const GraphAnalysisPage = React.lazy(() => import('../pages/industrial/GraphAnalysisPage'));
const ControlPage = React.lazy(() => import('../pages/industrial/ControlPage'));
const RealTimeOptimizationPage = React.lazy(() => import('../pages/industrial/RealTimeOptimizationPage'));
const PDMPage = React.lazy(() => import('../pages/industrial/PDMPage'));
const TestChartsPage = React.lazy(() => import('../pages/industrial/TestChartsPage'));

const Overview = React.lazy(() => import('../pages/Overview.jsx'));
const Monitoring = React.lazy(() => import('../pages/Monitoring.jsx'));
const Optimization = React.lazy(() => import('../pages/Optimization.jsx'));
const Maintenance = React.lazy(() => import('../pages/Maintenance.jsx'));
const Alarms = React.lazy(() => import('../pages/Alarms.jsx'));
const ThreeDAnalysis = React.lazy(() => import('../pages/ThreeDAnalysis.jsx'));
const Checklist = React.lazy(() => import('../pages/Checklist.jsx'));
const Connection = React.lazy(() => import('../pages/Connection.jsx'));
const DataLogger = React.lazy(() => import('../pages/DataLogger.jsx'));
const CSMPage = React.lazy(() => import('../pages/CSMPage.jsx'));
const ThermovisionPage = React.lazy(() => import('../pages/ThermovisionPage.jsx'));

const AppRouter = () => {
  const { isAuthenticated } = useSelector((state) => state.auth);

  return (
    <BrowserRouter>
      <Suspense fallback={<LoadingSpinner message="Loading Dashboard..." />}>
        <Routes>
          <Route 
            path="/login" 
            element={isAuthenticated ? <Navigate to="/" replace /> : <Login />} 
          />

          <Route
            path="/"
            element={
              <ProtectedRoute>
                <IndustrialLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<DisplayPage />} />
            <Route path="dashboard" element={<DisplayPage />} />
            <Route path="test-charts" element={<TestChartsPage />} />
            <Route path="checklist" element={<Checklist />} />
            <Route path="alarms" element={<Alarms />} />
            <Route path="graph-analysis" element={<GraphAnalysisPage />} />
            <Route path="3d-analysis" element={<ThreeDAnalysis />} />
            <Route path="real-time-op" element={<RealTimeOptimizationPage />} />
            <Route path="pdm" element={<PDMPage />} />
            <Route path="dvr" element={<Monitoring />} />
            <Route path="reporting" element={<Overview />} />
            <Route path="connection" element={<Connection />} />
            <Route path="data-loggers" element={<DataLogger />} />
            <Route path="databases" element={<Overview />} />
            <Route path="csm" element={<CSMPage />} />
            <Route path="thermo-vision" element={<ThermovisionPage />} />

            <Route
              path="control"
              element={
                <ProtectedRoute requiredRoles={['admin', 'engineer', 'operator']}>
                  <ControlPage />
                </ProtectedRoute>
              }
            />

            <Route path="monitoring" element={<Monitoring />} />
            <Route path="optimization" element={<Optimization />} />
            <Route path="maintenance" element={<Maintenance />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  );
};

export default AppRouter;
