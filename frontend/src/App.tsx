import { BrowserRouter as Router, Routes, Route } from 'react-router-dom'
import Layout from './components/Layout'
import Dashboard from './pages/Dashboard'
import DataIngestion from './pages/DataIngestion'

function App() {
  return (
    <Router>
      <Layout>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/ingestion" element={<DataIngestion />} />
        </Routes>
      </Layout>
    </Router>
  )
}

export default App
