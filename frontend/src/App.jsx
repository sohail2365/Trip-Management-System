import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import { isLoggedIn } from './api/client';
import Layout from './components/Layout';
import Login from './pages/Login';
import Signup from './pages/Signup';
import Dashboard from './pages/Dashboard';
import Fuel from './pages/Fuel';
import Trips from './pages/Trips';
import TripDetail from './pages/TripDetail';
import Clients from './pages/Clients';
import Vehicles from './pages/Vehicles';
import Drivers from './pages/Drivers';
import Conductors from './pages/Conductors';
import Maintenance from './pages/Maintenance';
import Reports from './pages/Reports';
import Receipts from './pages/Receipts';
import ReceiptDetail from './pages/ReceiptDetail';
import Settings from './pages/Settings';
import StaffPayments from './pages/StaffPayments';
import StaffDetail from './pages/StaffDetail';
import VehicleDetail from './pages/VehicleDetail';

function ProtectedRoute({ children }) {
  if (!isLoggedIn()) return <Navigate to="/login" replace />;
  return children;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/signup" element={<Signup />} />

        <Route
          element={
            <ProtectedRoute>
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route path="/" element={<Dashboard />} />
          <Route path="/trips" element={<Trips />} />
          <Route path="/trips/:id" element={<TripDetail />} />
          <Route path="/receipts" element={<Receipts />} />
          <Route path="/receipts/:id" element={<ReceiptDetail />} />
          <Route path="/clients" element={<Clients />} />
          <Route path="/vehicles" element={<Vehicles />} />
          <Route path="/vehicles/:id" element={<VehicleDetail />} />
          <Route path="/drivers" element={<Drivers />} />
          <Route path="/drivers/:id" element={<StaffDetail staffType="driver" />} />
          <Route path="/conductors" element={<Conductors />} />
          <Route path="/conductors/:id" element={<StaffDetail staffType="conductor" />} />
          <Route path="/staff-payments" element={<StaffPayments />} />
          <Route path="/maintenance" element={<Maintenance />} />
          <Route path="/reports" element={<Reports />} />
          <Route path="/fuel" element={<Fuel />} />
          <Route path="/settings" element={<Settings />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}