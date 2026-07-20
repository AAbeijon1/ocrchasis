import { useState, useCallback, useEffect } from 'react'
import axios from 'axios'
import API_BASE from '../config.js'

export default function useSessions() {
  const [sessions, setSessions] = useState([])
  const [refreshing, setRefreshing] = useState(false)

  const fetchSessions = useCallback(async () => {
    setRefreshing(true)
    try {
      const res = await axios.get(`${API_BASE}/api/v1/sessions/report?t=${Date.now()}`, { timeout: 5000 })
      if (res.data.success && res.data.sessions) {
        setSessions(res.data.sessions)
      }
    } catch { }
    setRefreshing(false)
  }, [])

  useEffect(() => { fetchSessions() }, [fetchSessions])

  return { sessions, refreshing, fetchSessions }
}
