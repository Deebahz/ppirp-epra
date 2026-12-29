import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import axios from 'axios'
import ReactMarkdown from 'react-markdown'
import { Activity, BarChart3, BookOpen, Bot, Calculator, ChevronRight, Droplets, GitCompareArrows, History, Search, Send, ShieldCheck, TrendingUp, Upload } from 'lucide-react'
import './App.css'

const PriceTrendChart = lazy(() => import('./PriceTrendChart.jsx'))

const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL || '' })
const names = { PMS: 'Super Petrol', AGO: 'Diesel', IK: 'Kerosene' }

function formatPrice(value) {
  return `KSh ${Number(value).toFixed(2)}`
}

function App() {
  const [isAdminRoute, setIsAdminRoute] = useState(() =>
    window.location.pathname.replace(/\/+$/, '') === '/admin')
  const [activeTab, setActiveTab] = useState(() =>
    window.location.pathname.replace(/\/+$/, '') === '/admin' ? 'admin-login' : 'chat')
  const [isAdmin, setIsAdmin] = useState(false)
  const [towns, setTowns] = useState([])
  const [prices, setPrices] = useState([])
  const [period, setPeriod] = useState(null)
  const [town, setTown] = useState('')
  const [fuel, setFuel] = useState('PMS')
  const [trend, setTrend] = useState([])
  const [messages, setMessages] = useState([{ role: 'assistant', text: 'Ask about pump prices or information in the indexed EPRA documents. Answers are grounded in the data folder and include source references.' }])
  const [message, setMessage] = useState('')
  const [chatLoading, setChatLoading] = useState(false)
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [searchLoading, setSearchLoading] = useState(false)
  const [knowledgeStatus, setKnowledgeStatus] = useState(null)
  const [indexing, setIndexing] = useState(false)
  const [indexMessage, setIndexMessage] = useState('')
  const [compareTown, setCompareTown] = useState('')
  const [compareTown2, setCompareTown2] = useState('')
  const [compareFuel, setCompareFuel] = useState('PMS')
  const [comparison, setComparison] = useState(null)
  const [litres, setLitres] = useState('50')
  const [cost, setCost] = useState(null)
  const [priceToolError, setPriceToolError] = useState('')
  const [comparisonUnavailable, setComparisonUnavailable] = useState(false)
  const [costUnavailable, setCostUnavailable] = useState(false)
  const [documents, setDocuments] = useState([])
  const [operatorEmail, setOperatorEmail] = useState('')
  const [operatorPassword, setOperatorPassword] = useState('')
  const [adminLoginError, setAdminLoginError] = useState('')
  const [adminLoginLoading, setAdminLoginLoading] = useState(false)
  const [reviewQueue, setReviewQueue] = useState([])
  const [reviewPrices, setReviewPrices] = useState(null)
  const [reviewExtracted, setReviewExtracted] = useState(null)
  const [reviewError, setReviewError] = useState('')
  const [selectedFile, setSelectedFile] = useState(null)
  const [uploadType, setUploadType] = useState('legal_instrument')
  const [uploading, setUploading] = useState(false)
  const [uploadMessage, setUploadMessage] = useState('')
  const [ingestionQueue, setIngestionQueue] = useState([])
  const [auditTrail, setAuditTrail] = useState([])
  const [auditLoading, setAuditLoading] = useState(false)
  const [auditError, setAuditError] = useState('')

  async function refreshKnowledgeStatus() {
    try { const response = await api.get('/api/v1/knowledge/status'); setKnowledgeStatus(response.data) }
    catch { setKnowledgeStatus(null) }
  }

  async function indexKnowledge() {
    setIndexing(true)
    setIndexMessage('Indexing source documents…')
    try {
      const response = await api.post('/api/v1/knowledge/index', {}, { auth: { username: operatorEmail, password: operatorPassword } })
      setIndexMessage(`Index ready: ${response.data.chunks} passages.`)
      await refreshKnowledgeStatus()
    } catch (error) { setIndexMessage(error.response?.data?.detail || 'Indexing failed. Check backend configuration.') }
    finally { setIndexing(false); setOperatorPassword('') }
  }

  useEffect(() => {
    let mounted = true
    api.get('/api/v1/knowledge/status').then((response) => {
      if (mounted) setKnowledgeStatus(response.data)
    }).catch(() => { if (mounted) setKnowledgeStatus(null) })
    return () => { mounted = false }
  }, [])

  useEffect(() => {
    if (!isAdmin) return
    Promise.all([api.get('/api/v1/towns'), api.get('/api/v1/prices/current')])
      .then(([townResponse, priceResponse]) => {
        setTowns(townResponse.data.towns)
        setTown(townResponse.data.towns[0] || '')
        setCompareTown(townResponse.data.towns[0] || '')
        setCompareTown2(townResponse.data.towns[1] || townResponse.data.towns[0] || '')
        setPrices(priceResponse.data.prices)
        setPeriod(priceResponse.data.period)
      })
      .catch(() => undefined)
  }, [isAdmin])

  useEffect(() => {
    if (!town) return
    api.get('/api/v1/analytics/trends', { params: { town, fuel } })
      .then((response) => setTrend(response.data.points))
      .catch(() => setTrend([]))
  }, [town, fuel])

  const cheapest = useMemo(() =>
    [...prices].filter((item) => item.fuel_code === fuel).sort((a, b) => a.price - b.price).slice(0, 5),
  [prices, fuel])

  async function sendChat(event) {
    event.preventDefault()
    const question = message.trim()
    if (!question) return
    setMessages((items) => [...items, { role: 'user', text: question }])
    setMessage('')
    setChatLoading(true)
    try {
      const history = messages.filter((item) => item.role === 'user' || item.role === 'assistant').slice(-12).map(({ role, text }) => ({ role, content: text }))
      const response = await api.post('/api/v1/chat', { message: question, history })
      setMessages((items) => [...items, { role: 'assistant', text: response.data.answer, sources: response.data.sources }])
    } catch {
      setMessages((items) => [...items, { role: 'assistant', text: 'The service is currently unavailable. Please try again.' }])
    } finally {
      setChatLoading(false)
    }
  }

  async function searchRegulations(event) {
    event.preventDefault()
    if (query.trim().length < 2) return
    setSearchLoading(true)
    try {
      const response = await api.get('/api/v1/regulations/search', { params: { q: query, limit: 8 } })
      setResults(response.data.results)
    } catch {
      setResults([])
    } finally {
      setSearchLoading(false)
    }
  }

  async function comparePrices(event) {
    event.preventDefault()
    setPriceToolError('')
    setComparisonUnavailable(false)
    setComparison(null)
    try {
      const response = await api.get('/api/v1/prices/compare', { params: { town1: compareTown, town2: compareTown2, fuel: compareFuel } })
      setComparison(response.data)
      if (!response.data.town1 || !response.data.town2) {
        setComparisonUnavailable(true)
      }
    } catch (error) {
      if (error.response?.status === 404) {
        setComparisonUnavailable(true)
      } else {
        setPriceToolError(error.response?.data?.detail || 'Comparison is unavailable.')
      }
    }
  }

  async function calculateCost(event) {
    event.preventDefault()
    setPriceToolError('')
    setCostUnavailable(false)
    setCost(null)
    try {
      const response = await api.post('/api/v1/calculator/fuel-cost', { town, fuel, litres: Number(litres) })
      setCost(response.data)
    } catch (error) {
      if (error.response?.status === 404) {
        setCostUnavailable(true)
      } else {
        setPriceToolError(error.response?.data?.detail || 'No approved price is available for this selection.')
      }
    }
  }

  async function loadReviewQueue() {
    setReviewError('')
    try {
      const response = await api.get('/api/v1/admin/publications', { auth: { username: operatorEmail, password: operatorPassword } })
      setReviewQueue(response.data.publications)
    } catch (error) { setReviewError(error.response?.data?.detail || 'Review access failed. Check reviewer credentials.') }
  }

  async function loginAdmin(event) {
    event.preventDefault()
    setAdminLoginError('')
    setAdminLoginLoading(true)
    try {
      await api.post('/api/v1/admin/login', {}, {
        auth: { username: operatorEmail, password: operatorPassword },
      })
      setIsAdmin(true)
      setActiveTab('overview')
    } catch (error) {
      setAdminLoginError(error.response?.data?.detail || 'Administrator sign-in failed.')
    } finally {
      setAdminLoginLoading(false)
    }
  }

  function signOutAdmin() {
    window.history.replaceState({}, '', '/')
    setIsAdminRoute(false)
    setIsAdmin(false)
    setActiveTab('chat')
    setOperatorEmail('')
    setOperatorPassword('')
    setReviewQueue([])
    setIngestionQueue([])
    setAuditTrail([])
    setReviewPrices(null)
    setReviewExtracted(null)
  }

  function selectAdminTab(tab) {
    setActiveTab(tab)
    if (tab === 'admin') loadReviewQueue()
    if (tab === 'audit') loadAuditTrail()
  }

  async function loadAuditTrail() {
    setAuditLoading(true)
    setAuditError('')
    try {
      const response = await api.get('/api/v1/admin/audit', {
        auth: { username: operatorEmail, password: operatorPassword },
      })
      setAuditTrail(response.data.audit)
    } catch (error) {
      setAuditError(error.response?.data?.detail || 'Could not load the audit trail.')
    } finally {
      setAuditLoading(false)
    }
  }

  async function loadIngestionQueue() {
    try {
      const response = await api.get('/api/v1/admin/ingestion', { auth: { username: operatorEmail, password: operatorPassword } })
      setIngestionQueue(response.data.ingestion)
    } catch (error) {
      setReviewError(error.response?.data?.detail || 'Could not load ingestion status.')
    }
  }

  async function uploadDocument(event) {
    event.preventDefault()
    if (!selectedFile) return
    setUploading(true)
    setUploadMessage('Uploading and starting automated ingestion…')
    setReviewError('')
    const form = new FormData()
    form.append('file', selectedFile)
    form.append('publication_type', uploadType)
    try {
      const response = await api.post('/api/v1/admin/uploads', form, {
        auth: { username: operatorEmail, password: operatorPassword },
        headers: { 'Content-Type': 'multipart/form-data' },
      })
      setUploadMessage(`Accepted ingestion ${response.data.ingestion_id}. Processing status is shown below.`)
      setSelectedFile(null)
      event.target.reset()
      await loadIngestionQueue()
      await loadReviewQueue()
    } catch (error) {
      setUploadMessage('')
      setReviewError(error.response?.data?.detail || 'Upload failed.')
    } finally {
      setUploading(false)
    }
  }

  async function loadReviewDetails(publication) {
    setReviewError('')
    setReviewPrices(null)
    setReviewExtracted(null)
    try {
      const endpoint = publication.publication_type === 'pump_price_schedule' ? 'prices' : 'extracted'
      const response = await api.get(`/api/v1/admin/publications/${publication.publication_id}/${endpoint}`, { auth: { username: operatorEmail, password: operatorPassword } })
      if (endpoint === 'prices') setReviewPrices(response.data)
      else setReviewExtracted(response.data)
    } catch (error) { setReviewError(error.response?.data?.detail || 'Could not load source records.') }
  }

  async function decidePublication(publicationId, decision) {
    setReviewError('')
    try {
      if (decision === 'reject' && !window.confirm('Reject all price records in this publication?')) return
      await api.post(`/api/v1/admin/publications/${publicationId}/${decision}`, decision === 'reject' ? { reason: 'Rejected during manual review.' } : {}, { auth: { username: operatorEmail, password: operatorPassword } })
      const publication = reviewQueue.find((item) => item.publication_id === publicationId)
      if (decision === 'approve' && publication?.publication_type === 'pump_price_schedule') {
        await api.post(`/api/v1/admin/publications/${publicationId}/publish`, {}, {
          auth: { username: operatorEmail, password: operatorPassword },
        })
      }
      setReviewPrices(null)
      setReviewExtracted(null)
      await loadReviewQueue()
    } catch (error) { setReviewError(error.response?.data?.detail || 'Review action failed.') }
  }

  async function openPublicationSource(publicationId) {
    setReviewError('')
    const preview = window.open('about:blank', '_blank')
    if (!preview) { setReviewError('Allow the source preview window, then try again.'); return }
    try {
      const response = await api.get(`/api/v1/admin/publications/${publicationId}/source`, { auth: { username: operatorEmail, password: operatorPassword }, responseType: 'blob' })
      const objectUrl = URL.createObjectURL(response.data)
      preview.location.href = objectUrl
      window.setTimeout(() => URL.revokeObjectURL(objectUrl), 60000)
    } catch (error) { preview.close(); setReviewError(error.response?.data?.detail || 'Could not open the source file.') }
  }

  useEffect(() => {
    if (activeTab !== 'regulations') return
    api.get('/api/v1/regulations/documents').then((response) => setDocuments(response.data.documents)).catch(() => setDocuments([]))
  }, [activeTab])

  useEffect(() => {
    if (activeTab !== 'admin' || !operatorEmail || !operatorPassword) return undefined
    let active = true
    const refresh = () => {
      api.get('/api/v1/admin/ingestion', { auth: { username: operatorEmail, password: operatorPassword } })
        .then((response) => { if (active) setIngestionQueue(response.data.ingestion) })
        .catch(() => undefined)
    }
    refresh()
    const timer = window.setInterval(refresh, 4000)
    return () => { active = false; window.clearInterval(timer) }
  }, [activeTab, operatorEmail, operatorPassword])

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark"><Droplets size={22} /></div><div><strong>PPIRP</strong><span>Energy Intelligence</span></div></div>
        <nav>
          {!isAdmin && !isAdminRoute && <button className={activeTab === 'chat' ? 'active' : ''} onClick={() => setActiveTab('chat')}><Bot size={18} />AI Assistant</button>}
          {isAdmin && <>
            <button className={activeTab === 'overview' ? 'active' : ''} onClick={() => selectAdminTab('overview')}><BarChart3 size={18} />Overview</button>
            <button className={activeTab === 'regulations' ? 'active' : ''} onClick={() => selectAdminTab('regulations')}><BookOpen size={18} />Regulations</button>
            <button className={activeTab === 'admin' ? 'active' : ''} onClick={() => selectAdminTab('admin')}><ShieldCheck size={18} />Review Queue</button>
            <button className={activeTab === 'audit' ? 'active' : ''} onClick={() => selectAdminTab('audit')}><History size={18} />Audit Trail</button>
          </>}
        </nav>
        {isAdmin && <button className="admin-sign-in" onClick={signOutAdmin}>Sign out</button>}
        <div className="trust-note"><ShieldCheck size={18} /><div><strong>Verified sources</strong><span>EPRA publications</span></div></div>
      </aside>

      <main>
        {activeTab === 'admin-login' && !isAdmin && isAdminRoute && (
          <section className="admin-login-page">
            <header className="page-header"><div><p className="eyebrow">ADMINISTRATOR ACCESS</p><h1>Sign in</h1><p className="muted">Use an administrator or reviewer account to access staff tools.</p></div></header>
            <form className="admin-login panel" onSubmit={loginAdmin}>
              <label>Email<input value={operatorEmail} onChange={(event) => setOperatorEmail(event.target.value)} autoComplete="username" /></label>
              <label>Password<input type="password" value={operatorPassword} onChange={(event) => setOperatorPassword(event.target.value)} autoComplete="current-password" /></label>
              <button className="index-button" type="submit" disabled={!operatorEmail || !operatorPassword || adminLoginLoading}>{adminLoginLoading ? 'Signing in…' : 'Sign in'}</button>
            </form>
            {adminLoginError && <p className="tool-error">{adminLoginError}</p>}
          </section>
        )}

        {activeTab === 'overview' && isAdmin && (
          <>
            <header className="page-header">
              <div><p className="eyebrow">PETROLEUM MARKET</p><h1>Price overview</h1></div>
              {period && <div className="period-badge">{period.effective_date} — {period.expiry_date}</div>}
            </header>
            <section className="controls">
              <label>Town<select value={town} onChange={(event) => setTown(event.target.value)}>{towns.map((item) => <option key={item}>{item}</option>)}</select></label>
              <label>Fuel type<select value={fuel} onChange={(event) => setFuel(event.target.value)}><option value="PMS">Super Petrol</option><option value="AGO">Diesel</option><option value="IK">Kerosene</option></select></label>
            </section>
            <section className="stats-grid">
              {['PMS', 'AGO', 'IK'].map((code) => {
                const item = prices.find((row) => row.town === town && row.fuel_code === code)
                return <div className="stat-card" key={code}><div className="stat-icon"><Droplets size={17} /></div><span>{names[code]}</span><strong>{item ? formatPrice(item.price) : '—'} <small>/ litre</small></strong></div>
              })}
            </section>
            <section className="content-grid">
              <div className="panel chart-panel">
                <div className="panel-heading"><div><p className="eyebrow">HISTORICAL TREND</p><h2>{town}</h2></div><TrendingUp size={20} /></div>
                <div className="chart-wrap">
                  {trend.length ? <Suspense fallback={<div className="empty-chart">Loading chart…</div>}><PriceTrendChart points={trend} formatPrice={formatPrice} /></Suspense> : <div className="empty-chart">Select a town to view history</div>}
                </div>
              </div>
              <div className="panel ranking-panel">
                <div className="panel-heading"><div><p className="eyebrow">LOWEST PRICES</p><h2>Top locations</h2></div></div>
                <div className="ranking-list">
                  {cheapest.map((item, index) => <button key={item.town} onClick={() => setTown(item.town)}><span className="rank">{index + 1}</span><span className="town-name">{item.town}</span><strong>{formatPrice(item.price)}</strong><ChevronRight size={16} /></button>)}
                  {!cheapest.length && <p className="muted">No prices available.</p>}
                </div>
              </div>
            </section>
            <section className="tools-grid">
              <div className="panel tool-panel">
                <div className="panel-heading"><div><p className="eyebrow">GEOGRAPHIC COMPARISON</p><h2>Compare published prices</h2></div><GitCompareArrows size={20} /></div>
                <form className="tool-form" onSubmit={comparePrices}>
                  <label>First town<select value={compareTown} onChange={(event) => setCompareTown(event.target.value)}>{towns.map((item) => <option key={item}>{item}</option>)}</select></label>
                  <label>Second town<select value={compareTown2} onChange={(event) => setCompareTown2(event.target.value)}>{towns.map((item) => <option key={item}>{item}</option>)}</select></label>
                  <label>Fuel<select value={compareFuel} onChange={(event) => setCompareFuel(event.target.value)}><option value="PMS">Super Petrol</option><option value="AGO">Diesel</option><option value="IK">Kerosene</option></select></label>
                  <button type="submit" disabled={!period || !prices.length}>Compare</button>
                </form>
                {comparison && <p className="tool-result">{comparison.town1 && comparison.town2 ? `${comparison.town1.town}: ${formatPrice(comparison.town1.price)} · ${comparison.town2.town}: ${formatPrice(comparison.town2.price)} · Difference: ${formatPrice(Math.abs(comparison.difference))}` : 'No approved records are available for this comparison.'}</p>}
                {(comparisonUnavailable || (!period || !prices.length)) && <p className="muted">No approved price records are available for comparison. A reviewer must publish a current price schedule first.</p>}
              </div>
              <div className="panel tool-panel">
                <div className="panel-heading"><div><p className="eyebrow">FUEL EXPENDITURE</p><h2>Estimate fuel cost</h2></div><Calculator size={20} /></div>
                <form className="tool-form calculator-form" onSubmit={calculateCost}>
                  <label>Town<select value={town} onChange={(event) => setTown(event.target.value)}>{towns.map((item) => <option key={item}>{item}</option>)}</select></label>
                  <label>Fuel<select value={fuel} onChange={(event) => setFuel(event.target.value)}><option value="PMS">Super Petrol</option><option value="AGO">Diesel</option><option value="IK">Kerosene</option></select></label>
                  <label>Litres<input type="number" min="0.01" step="0.01" value={litres} onChange={(event) => setLitres(event.target.value)} /></label>
                  <button type="submit" disabled={!period || !prices.length}>Calculate</button>
                </form>
                {cost && <p className="tool-result">{cost.litres} L × {formatPrice(cost.price_per_litre)} = <strong>{formatPrice(cost.total_cost)}</strong> · {cost.effective_date} to {cost.expiry_date}</p>}
                {(costUnavailable || (!period || !prices.length)) && <p className="muted">No approved price is available for a fuel-cost estimate. A reviewer must publish a current price schedule first.</p>}
              </div>
            </section>
            {priceToolError && <p className="tool-error">{priceToolError}</p>}
          </>
        )}

        {activeTab === 'chat' && (
          <section className="chat-layout">
            <header className="page-header"><div><p className="eyebrow">AI ASSISTANT</p><h1>Ask PPIRP</h1></div></header>
            <div className="chat-panel">
              <div className="messages">
                {messages.map((item, index) => <div className={`message ${item.role}`} key={index}>{item.role === 'assistant' && <div className="bot-avatar"><Bot size={17} /></div>}<div className="message-content">{item.role === 'assistant' ? <div className="markdown-body"><ReactMarkdown>{item.text}</ReactMarkdown></div> : <p>{item.text}</p>}{item.sources?.length > 0 && <div className="sources">{item.sources.map((source, sourceIndex) => <span key={sourceIndex}><ShieldCheck size={13} />{source.title}{source.page ? ` · p. ${source.page}` : ''}</span>)}</div>}</div></div>)}
                {chatLoading && <div className="message assistant"><div className="bot-avatar"><Bot size={17} /></div><p>Searching verified data…</p></div>}
              </div>
              <form className="chat-form" onSubmit={sendChat}><input value={message} onChange={(event) => setMessage(event.target.value)} placeholder="Ask, for example: What is the diesel price in Nairobi?" /><button type="submit" aria-label="Send"><Send size={18} /></button></form>
            </div>
          </section>
        )}

        {activeTab === 'regulations' && isAdmin && (
          <section>
            <header className="page-header"><div><p className="eyebrow">DATA FOLDER SOURCES</p><h1>Regulatory library</h1><p className="muted">Semantic search across PDFs and Word documents in data/.</p></div><div className="index-controls"><button className="index-button" onClick={indexKnowledge} disabled={indexing}>{indexing ? 'Indexing…' : 'Build / refresh index'}</button></div></header>
            <div className="index-status">{knowledgeStatus ? `${knowledgeStatus.indexed_documents} / ${knowledgeStatus.source_documents} documents indexed · ${knowledgeStatus.chunks} passages` : 'Knowledge index status unavailable'}{indexMessage && <span>{indexMessage}</span>}</div>
            <form className="search-form" onSubmit={searchRegulations}><Search size={19} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search a regulation, licence, levy or requirement" /><button type="submit">Search</button></form>
            <div className="search-results">
              {searchLoading && <p className="muted">Searching documents…</p>}
              {!searchLoading && results.map((result, index) => <article className="document-result" key={`${result.document}-${index}`}><div className="document-icon"><BookOpen size={18} /></div><div><h2>{result.title}</h2><p>{result.snippet}</p><span>{result.document}{result.page ? ` · Page ${result.page}` : result.section ? ` · ${result.section}` : ''} · Status: {result.document_status}</span></div></article>)}
              {!searchLoading && query && !results.length && <p className="muted">No matching text found in the available PDF documents.</p>}
            </div>
            <section className="document-library"><div className="panel-heading"><div><p className="eyebrow">INDEXED LOCAL FILES</p><h2>Document explorer</h2></div></div>{documents.map((doc) => <article className="library-row" key={`${doc.document_id}-${doc.version_id}`}><BookOpen size={16} /><div><strong>{doc.title}</strong><span>{doc.document_type} · {doc.document_status}{doc.section_count ? ` · ${doc.section_count} indexed sections` : ''}</span></div>{doc.download_url && <a href={`${api.defaults.baseURL}${doc.download_url}`} target="_blank" rel="noreferrer">Open source</a>}</article>)}{!documents.length && <p className="muted">No document metadata is indexed yet.</p>}</section>
          </section>
        )}

        {activeTab === 'admin' && isAdmin && (
          <section>
            <header className="page-header"><div><p className="eyebrow">STAFF ONLY</p><h1>Document management</h1><p className="muted">Upload source documents, monitor automated ingestion, inspect extracted information and approve publication.</p></div></header>
            <form className="upload-panel panel" onSubmit={uploadDocument}>
              <div className="panel-heading"><div><p className="eyebrow">AUTOMATED INGESTION</p><h2>Upload a document</h2></div><Upload size={20} /></div>
              <div className="upload-controls">
                <label>Publication type<select value={uploadType} onChange={(event) => setUploadType(event.target.value)}><option value="pump_price_schedule">Pump-price schedule (CSV)</option><option value="legal_instrument">Legal instrument (PDF/DOCX)</option><option value="guideline">Guideline (PDF/DOCX)</option><option value="policy">Policy (PDF/DOCX)</option><option value="other">Other document (PDF/DOCX)</option></select></label>
                <label>Source file<input type="file" accept={uploadType === 'pump_price_schedule' ? '.csv,text/csv' : '.pdf,.docx'} onChange={(event) => setSelectedFile(event.target.files?.[0] || null)} /></label>
                <button type="submit" disabled={!selectedFile || uploading || !operatorEmail || !operatorPassword}>{uploading ? 'Uploading…' : 'Start ingestion'}</button>
              </div>
              {uploadMessage && <p className="upload-message">{uploadMessage}</p>}
            </form>
            {reviewError && <p className="tool-error">{reviewError}</p>}
            <section className="panel ingestion-panel">
              <div className="panel-heading"><div><p className="eyebrow">LIVE PROCESSING</p><h2>Ingestion monitor</h2></div><Activity size={20} /></div>
              <div className="review-scroll"><table><thead><tr><th>Ingestion</th><th>Source</th><th>Status</th><th>Processed</th><th>Failed</th><th>Completed</th></tr></thead><tbody>{ingestionQueue.map((item) => <tr key={item.id}><td>{item.id}</td><td>{item.source}</td><td><span className={`status-badge status-${item.status}`}>{item.status}</span></td><td>{item.records_processed}</td><td>{item.records_failed}</td><td>{item.completed_at || '—'}</td></tr>)}</tbody></table></div>
              {!ingestionQueue.length && <p className="empty-admin">Load the queue to monitor ingestion jobs.</p>}
            </section>
            <div className="review-list">{reviewQueue.map((item) => <article className="document-result" key={item.publication_id}><div className="document-icon"><BookOpen size={18} /></div><div className="review-item"><h2>{item.title}</h2><p>{item.source_path} · {item.publication_type} · {item.price_records} candidate price records</p><div className="review-actions"><button onClick={() => loadReviewDetails(item)}>Inspect extracted information</button><button onClick={() => openPublicationSource(item.publication_id)}>Open source</button><button className="approve-action" onClick={() => decidePublication(item.publication_id, 'approve')}>Approve and publish</button><button className="reject-action" onClick={() => decidePublication(item.publication_id, 'reject')}>Reject</button></div></div></article>)}</div>
            {reviewPrices && <div className="panel review-table"><div className="panel-heading"><div><p className="eyebrow">SOURCE RECORDS</p><h2>{reviewPrices.source_path}</h2></div><button onClick={() => setReviewPrices(null)}>Close</button></div><div className="review-scroll"><table><thead><tr><th>Town</th><th>Fuel</th><th>Price / litre</th><th>Effective</th><th>Source row</th></tr></thead><tbody>{reviewPrices.prices.map((row, index) => <tr key={`${row.town}-${row.fuel_code}-${index}`}><td>{row.town}</td><td>{row.fuel_code}</td><td>{formatPrice(row.price_per_litre)}</td><td>{row.effective_from} – {row.effective_to}</td><td>{row.source_locator}</td></tr>)}</tbody></table></div></div>}
            {reviewExtracted && <div className="panel review-table"><div className="panel-heading"><div><p className="eyebrow">EXTRACTED INFORMATION</p><h2>{reviewExtracted.source_path}</h2></div><button onClick={() => setReviewExtracted(null)}>Close</button></div><div className="extracted-list">{reviewExtracted.chunks.map((chunk, index) => <article key={`${chunk.page}-${index}`}><strong>{chunk.section || `Page ${chunk.page || '—'}`}</strong><p>{chunk.text}</p></article>)}</div></div>}
          </section>
        )}

        {activeTab === 'audit' && isAdmin && (
          <section>
            <header className="page-header">
              <div><p className="eyebrow">STAFF ACTIVITY</p><h1>Audit trail</h1><p className="muted">A chronological record of administrator and reviewer actions.</p></div>
              <button className="audit-refresh" onClick={loadAuditTrail} disabled={auditLoading}>{auditLoading ? 'Refreshing…' : 'Refresh log'}</button>
            </header>
            {auditError && <p className="tool-error">{auditError}</p>}
            <section className="panel audit-panel">
              <div className="panel-heading"><div><p className="eyebrow">LATEST EVENTS</p><h2>Administrative activity</h2></div><History size={20} /></div>
              <div className="review-scroll">
                <table>
                  <thead><tr><th>Timestamp</th><th>Actor</th><th>Role</th><th>Action</th><th>Entity</th><th>Details</th><th>IP address</th></tr></thead>
                  <tbody>{auditTrail.map((item) => <tr key={item.id}>
                    <td>{item.occurred_at}</td>
                    <td>{item.actor}</td>
                    <td>{item.role}</td>
                    <td><span className="audit-action">{item.action.replaceAll('_', ' ')}</span></td>
                    <td>{item.entity_type ? `${item.entity_type} #${item.entity_id ?? '—'}` : '—'}</td>
                    <td>{item.details ? JSON.stringify(item.details) : '—'}</td>
                    <td>{item.ip_address || '—'}</td>
                  </tr>)}</tbody>
                </table>
              </div>
              {!auditTrail.length && !auditLoading && <p className="empty-admin">No administrative activity has been recorded.</p>}
            </section>
          </section>
        )}
      </main>
    </div>
  )
}

export default App
