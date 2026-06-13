'use client'

import { useState, useEffect, useRef } from 'react'
import Markdown from 'markdown-to-jsx'

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

interface Tab {
  id: string
  jobId: string
  query: string
  status: 'loading' | 'completed' | 'error'
  report?: string
  progress?: string
  totalUrls?: number
  completedUrls?: number
  createdAt: number
}

export default function Home() {
  const [tabs, setTabs] = useState<Tab[]>([])
  const [activeTabId, setActiveTabId] = useState<string | null>(null)
  const [showLanding, setShowLanding] = useState(true)
  const [inputQuery, setInputQuery] = useState('')
  const pollingIntervalRef = useRef<NodeJS.Timeout | null>(null)

  // Load tabs from localStorage on mount
  useEffect(() => {
    const savedTabs = localStorage.getItem('research_tabs')
    if (savedTabs) {
      const parsedTabs = JSON.parse(savedTabs)
      setTabs(parsedTabs)
      if (parsedTabs.length > 0) {
        setShowLanding(false)
        const loadingTab = parsedTabs.find((t: Tab) => t.status === 'loading')
        if (loadingTab) {
          setActiveTabId(loadingTab.id)
          startPolling(loadingTab.jobId, loadingTab.id)
        } else {
          setActiveTabId(parsedTabs[0].id)
        }
      }
    }
  }, [])

  useEffect(() => {
    if (tabs.length > 0) {
      localStorage.setItem('research_tabs', JSON.stringify(tabs))
    }
  }, [tabs])

  const startPolling = (jobId: string, tabId: string) => {
    if (pollingIntervalRef.current) {
      clearInterval(pollingIntervalRef.current)
    }

    pollingIntervalRef.current = setInterval(async () => {
      try {
        const response = await fetch(`${API_BASE_URL}/report/${jobId}`)
        const data = await response.json()

        if (data.status === 'completed' && data.report) {
          clearInterval(pollingIntervalRef.current!)

          setTabs((prev) =>
            prev.map((tab) =>
              tab.id === tabId
                ? {
                    ...tab,
                    status: 'completed',
                    report: data.report,
                    progress: 'Report completed!',
                  }
                : tab
            )
          )
        } else if (data.status === 'error') {
          clearInterval(pollingIntervalRef.current!)

          setTabs((prev) =>
            prev.map((tab) =>
              tab.id === tabId
                ? {
                    ...tab,
                    status: 'error',
                    progress: data.message || 'An error occurred',
                  }
                : tab
            )
          )
        } else {
          setTabs((prev) =>
            prev.map((tab) =>
              tab.id === tabId
                ? {
                    ...tab,
                    progress: data.message || `Status: ${data.status}`,
                    totalUrls: data.total_urls,
                    completedUrls: data.completed_urls,
                  }
                : tab
            )
          )
        }
      } catch (error) {
        console.error('Polling error:', error)
      }
    }, 5000)
  }

  const handleSubmit = async (query: string) => {
    if (!query.trim()) return

    setShowLanding(false)

    const newTabId = `tab-${Date.now()}`
    const newTab: Tab = {
      id: newTabId,
      jobId: '',
      query: query.trim(),
      status: 'loading',
      progress: 'Starting research...',
      createdAt: Date.now(),
    }

    setTabs((prev) => [newTab, ...prev])
    setActiveTabId(newTabId)
    setInputQuery('')

    try {
      const response = await fetch(`${API_BASE_URL}/startup`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({ query: query.trim() }),
      })

      const data = await response.json()

      if (data.status === 'success' && data.scrape_job?.job_id) {
        const jobId = data.scrape_job.job_id

        setTabs((prev) =>
          prev.map((tab) =>
            tab.id === newTabId
              ? {
                  ...tab,
                  jobId,
                  progress: `Analyzing ${data.scrape_job.message}...`,
                }
              : tab
          )
        )

        startPolling(jobId, newTabId)
      } else {
        setTabs((prev) =>
          prev.map((tab) =>
            tab.id === newTabId
              ? {
                  ...tab,
                  status: 'error',
                  progress: 'Failed to start research',
                }
              : tab
          )
        )
      }
    } catch (error) {
      setTabs((prev) =>
        prev.map((tab) =>
          tab.id === newTabId
            ? {
                ...tab,
                status: 'error',
                progress: 'Network error occurred',
              }
            : tab
        )
      )
    }
  }

  const createNewTab = () => {
    setShowLanding(true)
    setActiveTabId(null)
  }

  const deleteTab = (tabId: string) => {
    const newTabs = tabs.filter((t) => t.id !== tabId)
    setTabs(newTabs)

    if (activeTabId === tabId) {
      if (newTabs.length > 0) {
        setActiveTabId(newTabs[0].id)
      } else {
        setShowLanding(true)
        setActiveTabId(null)
      }
    }

    if (newTabs.length === 0) {
      localStorage.removeItem('research_tabs')
    }
  }

  useEffect(() => {
    return () => {
      if (pollingIntervalRef.current) {
        clearInterval(pollingIntervalRef.current)
      }
    }
  }, [])

  const activeTab = tabs.find((t) => t.id === activeTabId)

  return (
    <div className="flex h-screen bg-[#212121]">
      {/* Sidebar */}
      <div className="w-64 bg-[#171717] flex flex-col border-r border-gray-800">
        <div className="p-3">
          <button
            onClick={createNewTab}
            className="w-full bg-transparent border border-gray-700 hover:bg-gray-800 text-gray-300 px-4 py-2.5 rounded-lg text-sm font-medium transition-colors flex items-center justify-center gap-2"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
            </svg>
            New chat
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-2">
          {tabs.map((tab) => (
            <div
              key={tab.id}
              className={`group relative mx-1 mb-1 px-3 py-2.5 rounded-lg cursor-pointer transition-colors ${
                activeTabId === tab.id
                  ? 'bg-gray-800'
                  : 'hover:bg-gray-800'
              }`}
              onClick={() => {
                setActiveTabId(tab.id)
                setShowLanding(false)
              }}
            >
              <div className="flex items-center gap-2">
                <svg className="w-4 h-4 text-gray-500 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
                </svg>
                <span className="text-sm text-gray-300 truncate flex-1">{tab.query}</span>
                <button
                  onClick={(e) => {
                    e.stopPropagation()
                    deleteTab(tab.id)
                  }}
                  className="opacity-0 group-hover:opacity-100 text-gray-500 hover:text-gray-300 transition-opacity"
                >
                  <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                  </svg>
                </button>
              </div>
              {tab.status === 'loading' && (
                <div className="mt-1.5 w-full bg-gray-700 rounded-full h-1">
                  <div className="bg-green-600 h-1 rounded-full w-1/3 animate-pulse"></div>
                </div>
              )}
            </div>
          ))}
        </div>

        <div className="p-3 border-t border-gray-800">
          <div className="flex items-center gap-2 px-2 py-1.5">
            <div className="w-7 h-7 rounded-full bg-gray-700 flex items-center justify-center text-xs text-gray-400">
              A
            </div>
            <span className="text-sm text-gray-400">ASH</span>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="flex-1 flex flex-col">
        {showLanding ? (
          /* Landing Page */
          <div className="flex-1 flex items-center justify-center p-8">
            <div className="max-w-3xl w-full space-y-8">
              <div className="text-center space-y-4">
                <div className="w-16 h-16 mx-auto bg-green-600 rounded-full flex items-center justify-center">
                  <span className="text-2xl font-bold text-white">A</span>
                </div>
                <h1 className="text-3xl font-semibold text-gray-200">
                  How can I help you today?
                </h1>
              </div>

              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  handleSubmit(inputQuery)
                }}
                className="relative"
              >
                <textarea
                  value={inputQuery}
                  onChange={(e) => setInputQuery(e.target.value)}
                  placeholder="Type your prompt here..."
                  rows={1}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault()
                      handleSubmit(inputQuery)
                    }
                  }}
                  className="w-full bg-[#2f2f2f] border border-gray-700 rounded-2xl px-4 py-3 pr-12 text-gray-200 placeholder-gray-500 focus:outline-none focus:border-gray-600 resize-none"
                  style={{ minHeight: '52px' }}
                />
                <button
                  type="submit"
                  disabled={!inputQuery.trim()}
                  className="absolute right-3 bottom-3 w-8 h-8 bg-gray-700 hover:bg-gray-600 disabled:bg-gray-800 disabled:cursor-not-allowed rounded-lg flex items-center justify-center transition-colors"
                >
                  <svg className="w-5 h-5 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 10l7-7m0 0l7 7m-7-7v18" />
                  </svg>
                </button>
              </form>

              <div className="grid grid-cols-3 gap-3">
                <button
                  onClick={() => setInputQuery('Analyze the telecom business in India')}
                  className="bg-[#2f2f2f] hover:bg-[#3f3f3f] border border-gray-700 rounded-xl p-4 text-left transition-colors"
                >
                  <div className="text-sm font-medium text-gray-300 mb-1">Telecom Analysis</div>
                  <div className="text-xs text-gray-500">Market research report</div>
                </button>
                <button
                  onClick={() => setInputQuery('Study electric vehicle market trends')}
                  className="bg-[#2f2f2f] hover:bg-[#3f3f3f] border border-gray-700 rounded-xl p-4 text-left transition-colors"
                >
                  <div className="text-sm font-medium text-gray-300 mb-1">EV Market</div>
                  <div className="text-xs text-gray-500">Investment insights</div>
                </button>
                <button
                  onClick={() => setInputQuery('Research AI industry growth')}
                  className="bg-[#2f2f2f] hover:bg-[#3f3f3f] border border-gray-700 rounded-xl p-4 text-left transition-colors"
                >
                  <div className="text-sm font-medium text-gray-300 mb-1">AI Industry</div>
                  <div className="text-xs text-gray-500">Growth analysis</div>
                </button>
              </div>

              <p className="text-xs text-center text-gray-600">
                ASH can make mistakes. Consider checking important information.
              </p>
            </div>
          </div>
        ) : activeTab ? (
          /* Active Tab Content */
          <div className="flex-1 flex flex-col overflow-hidden">
            <div className="flex-1 overflow-y-auto">
              <div className="max-w-3xl mx-auto px-4 py-8 space-y-6">
                {/* User Query */}
                <div className="flex gap-4">
                  <div className="w-8 h-8 rounded-full bg-gray-700 flex items-center justify-center text-sm text-gray-400 flex-shrink-0">
                    U
                  </div>
                  <div className="flex-1 pt-1">
                    <p className="text-gray-200">{activeTab.query}</p>
                  </div>
                </div>

                {/* Assistant Response */}
                <div className="flex gap-4">
                  <div className="w-8 h-8 rounded-full bg-green-600 flex items-center justify-center text-sm text-white flex-shrink-0">
                    A
                  </div>
                  <div className="flex-1 pt-1">
                    {activeTab.status === 'loading' ? (
                      <div className="space-y-3">
                        <p className="text-gray-400">{activeTab.progress || 'Processing...'}</p>
                        {activeTab.totalUrls && (
                          <div className="space-y-2">
                            <div className="flex items-center gap-2 text-sm text-gray-500">
                              <span>{activeTab.completedUrls || 0} / {activeTab.totalUrls} URLs processed</span>
                            </div>
                            <div className="w-full bg-gray-700 rounded-full h-1.5">
                              <div
                                className="bg-green-600 h-1.5 rounded-full transition-all duration-500"
                                style={{
                                  width: `${((activeTab.completedUrls || 0) / activeTab.totalUrls) * 100}%`,
                                }}
                              />
                            </div>
                          </div>
                        )}
                        {!activeTab.totalUrls && (
                          <div className="flex items-center gap-2">
                            <div className="w-2 h-2 bg-green-600 rounded-full animate-pulse"></div>
                            <div className="w-2 h-2 bg-green-600 rounded-full animate-pulse delay-75"></div>
                            <div className="w-2 h-2 bg-green-600 rounded-full animate-pulse delay-150"></div>
                          </div>
                        )}
                      </div>
                    ) : activeTab.status === 'completed' ? (
                      <div className="prose prose-invert prose-sm max-w-none">
                        <Markdown
                          options={{
                            overrides: {
                              h1: { props: { className: 'text-2xl font-bold text-gray-200 mb-3 mt-6' } },
                              h2: { props: { className: 'text-xl font-semibold text-gray-200 mb-2 mt-5' } },
                              h3: { props: { className: 'text-lg font-semibold text-gray-300 mb-2 mt-4' } },
                              p: { props: { className: 'text-gray-300 mb-3 leading-relaxed' } },
                              ul: { props: { className: 'text-gray-300 space-y-1 mb-3 ml-4' } },
                              ol: { props: { className: 'text-gray-300 space-y-1 mb-3 ml-4' } },
                              li: { props: { className: 'text-gray-300' } },
                              strong: { props: { className: 'text-gray-200 font-semibold' } },
                              a: { props: { className: 'text-green-500 hover:text-green-400 underline' } },
                              code: { props: { className: 'bg-gray-800 text-green-400 px-1 py-0.5 rounded text-sm' } },
                              pre: { props: { className: 'bg-gray-800 p-3 rounded-lg overflow-x-auto mb-3' } },
                            },
                          }}
                        >
                          {activeTab.report || ''}
                        </Markdown>
                      </div>
                    ) : (
                      <div className="text-red-400">
                        <p>{activeTab.progress}</p>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>

            {/* Input at bottom when in tab */}
            {activeTab.status === 'completed' && (
              <div className="border-t border-gray-800 p-4">
                <div className="max-w-3xl mx-auto">
                  <button
                    onClick={createNewTab}
                    className="w-full bg-[#2f2f2f] hover:bg-[#3f3f3f] border border-gray-700 rounded-xl px-4 py-3 text-gray-400 text-sm transition-colors"
                  >
                    Start a new research...
                  </button>
                </div>
              </div>
            )}
          </div>
        ) : null}
      </div>
    </div>
  )
}
