import React, { useState, useEffect, useCallback, useMemo, useRef } from 'react';

import api from './services/api';
import windowCache from './services/windowCache';
import {
  HONG_KONG_STATIONS,
  CANONICAL_CHANNELS,
  DATASET_CONFIGURATIONS,
  DEFAULT_CONFIG_ID,
  DEFAULT_CAPABILITIES_FALLBACK,
  getChannelsForConfig
} from './constants/datasetContract';

import Sidebar from './components/Sidebar';
import TopNavbar from './components/TopNavbar';
import KpiRow from './components/KpiRow';

import TrajectoryExplorerView from './views/TrajectoryExplorerView';
import MultiPollutantView from './views/MultiPollutantView';
import BenchmarkView from './views/BenchmarkView';
import StationAnalysisView from './views/StationAnalysisView';
import DataExplorerView from './views/DataExplorerView';
import LiveImputationView from './views/LiveImputationView';
import ExperimentHistoryView from './views/ExperimentHistoryView';
import ModelComparisonLabView from './views/ModelComparisonLabView';
import SettingsView from './views/SettingsView';

import GlobalSearchModal from './components/GlobalSearchModal';
import ExportModal from './components/ExportModal';
import ModelConfigModal from './components/ModelConfigModal';
import HelpModal from './components/HelpModal';

export default function App() {
  const [theme, setTheme] = useState(() => localStorage.getItem('ctdi_theme') || 'dark');
  const isDark = theme === 'dark';

  const [currentTab, setCurrentTab] = useState(() => {
    const hash = window.location.hash ? window.location.hash.replace('#', '') : '';
    return hash || 'dashboard';
  });
  useEffect(() => {
    const handleHash = () => {
      const hash = window.location.hash.replace('#', '');
      if (hash) setCurrentTab(hash);
    };
    window.addEventListener('hashchange', handleHash);
    return () => window.removeEventListener('hashchange', handleHash);
  }, []);

  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState(() => {
    if (typeof window !== 'undefined') {
      const params = new URLSearchParams(window.location.search);
      if (params.has('collapsed')) return params.get('collapsed') === 'true';
      return localStorage.getItem('ctdi_sidebar_collapsed') === 'true';
    }
    return false;
  });
  const [isPresentationMode] = useState(false);

  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const [isExportOpen, setIsExportOpen] = useState(false);
  const [isModelConfigOpen, setIsModelConfigOpen] = useState(false);
  const [isHelpOpen, setIsHelpOpen] = useState(false);

  // Authoritative Hong Kong state (Default configuration: hk-b, 11 channels)
  const [selectedConfig, setSelectedConfig] = useState(DEFAULT_CONFIG_ID);
  const [configurations, setConfigurations] = useState(DATASET_CONFIGURATIONS);
  const [capabilities, setCapabilities] = useState(DEFAULT_CAPABILITIES_FALLBACK);
  const [metadata, setMetadata] = useState(null);
  const [stations, setStations] = useState(HONG_KONG_STATIONS);
  const [selectedStation, setSelectedStation] = useState('CW');
  const [metrics, setMetrics] = useState([]);
  const [pollutantMetrics, setPollutantMetrics] = useState({});
  const [experiments, setExperiments] = useState([]);
  const [modelConfig, setModelConfig] = useState(null);
  const [healthInfo, setHealthInfo] = useState(null);
  const [backendOnline, setBackendOnline] = useState(false);

  const [sampleIdx, setSampleIdx] = useState(() => {
    const p = new URLSearchParams(window.location.search).get('sample');
    return p !== null && !isNaN(Number(p)) ? Number(p) : 0;
  });
  const [targetPollutant, setTargetPollutant] = useState('PM2.5');
  const [sampleData, setSampleData] = useState(null);
  const [sampleError, setSampleError] = useState(null);
  const [isLoadingSample, setIsLoadingSample] = useState(false);

  const activeChannelsList = useMemo(() => {
    if (metadata?.channels?.length > 0) return metadata.channels;
    return getChannelsForConfig(selectedConfig);
  }, [metadata, selectedConfig]);

  const availableChannels = useMemo(
    () => activeChannelsList.map(c => c.name),
    [activeChannelsList]
  );
  const totalWindowCount = metadata?.station_windows || 26281;

  // Reset targetPollutant to PM2.5 if user switched to a configuration that excludes the selected channel
  useEffect(() => {
    if (availableChannels.length > 0 && !availableChannels.includes(targetPollutant)) {
      setTargetPollutant(availableChannels[0]);
    }
  }, [availableChannels, targetPollutant]);

  const [visibleModels, setVisibleModels] = useState({
    groundTruth: true,
    observed: true,
    hiddenTarget: true,
    transformer: false,
    linear: false,
    knn: false,
    mlp: false
  });

  // Live simulation sandbox state (truthfully gated until Phase 4C-0)
  const [liveRate, setLiveRate] = useState(0.30);
  const [liveMechanism, setLiveMechanism] = useState('random');
  const [liveSeed, setLiveSeed] = useState(42);
  const [liveResult, setLiveResult] = useState(null);
  const [liveLoading, setLiveLoading] = useState(false);
  const [liveStep, setLiveStep] = useState('');

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'dark') {
      root.classList.add('dark');
    } else {
      root.classList.remove('dark');
    }
    localStorage.setItem('ctdi_theme', theme);
  }, [theme]);

  const toggleTheme = () => setTheme(prev => (prev === 'dark' ? 'light' : 'dark'));

  const toggleSidebar = () => {
    setIsSidebarCollapsed(prev => {
      const next = !prev;
      localStorage.setItem('ctdi_sidebar_collapsed', String(next));
      return next;
    });
  };

  useEffect(() => {
    const handleKeyDown = (e) => {
      const isMac = typeof navigator !== 'undefined' && navigator.platform?.toUpperCase().indexOf('MAC') >= 0;
      const modifier = isMac ? e.metaKey : e.ctrlKey;
      if (modifier && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setIsSearchOpen(prev => !prev);
      }
      if (modifier && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        toggleSidebar();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  const loadInitialData = useCallback(async () => {
    try {
      const initialStation = selectedStation || 'CW';
      const [health, capRes, cfgRes, stnsRes, meta, metList, polMets, exps, config] = await Promise.all([
        api.getHealth(initialStation),
        api.getCapabilities(),
        api.getConfigurations(),
        api.getStations(),
        api.getMetadata(initialStation, selectedConfig),
        api.getMetrics(initialStation),
        api.getPollutantMetrics(initialStation),
        api.getExperiments(),
        api.getModelConfig(initialStation, selectedConfig)
      ]);

      setHealthInfo(health);
      setBackendOnline(health.status === 'ok');
      if (capRes?.capabilities) setCapabilities(capRes.capabilities);
      if (cfgRes?.configurations?.length > 0) setConfigurations(cfgRes.configurations);
      if (stnsRes?.stations) setStations(stnsRes.stations);
      setMetadata(meta);
      setMetrics(metList || []);
      setPollutantMetrics(polMets || {});
      setExperiments(exps || []);
      setModelConfig(config);
    } catch (err) {
      console.warn('Initial data load completed with fallbacks:', err);
      setBackendOnline(false);
    }
  }, [selectedConfig]);

  useEffect(() => {
    loadInitialData();
  }, [loadInitialData]);

  useEffect(() => {
    const interval = setInterval(async () => {
      try {
        const health = await api.getHealth(selectedStation);
        setHealthInfo(health);
        setBackendOnline(health.status === 'ok');
      } catch {
        setBackendOnline(false);
      }
    }, 15000);
    return () => clearInterval(interval);
  }, [selectedStation]);

  const handleSelectStation = async (stationId) => {
    setSelectedStation(stationId);
    try {
      await api.selectStation(stationId);
      const [newHealth, newMeta, newConfig] = await Promise.all([
        api.getHealth(stationId),
        api.getMetadata(stationId, selectedConfig),
        api.getModelConfig(stationId, selectedConfig)
      ]);
      setHealthInfo(newHealth);
      setMetadata(newMeta);
      setModelConfig(newConfig);
    } catch (err) {
      console.warn('Failed to switch station metadata:', err);
    }
  };

  const handleSelectConfig = async (nextConfigId) => {
    setSelectedConfig(nextConfigId);
    try {
      const [newMeta, newConfig] = await Promise.all([
        api.getMetadata(selectedStation, nextConfigId),
        api.getModelConfig(selectedStation, nextConfigId)
      ]);
      setMetadata(newMeta);
      setModelConfig(newConfig);
    } catch (err) {
      console.warn('Failed to switch dataset configuration:', err);
    }
  };

  // Fetch sample telemetry with configuration-isolated cache & explicit purged-buffer error handling
  useEffect(() => {
    let isMounted = true;
    const cached = windowCache.get(selectedStation, sampleIdx, selectedConfig);
    if (cached) {
      setSampleData(cached);
      setSampleError(null);
      setIsLoadingSample(false);
      windowCache.preloadNeighbors(sampleIdx, selectedStation, totalWindowCount, selectedConfig);
      return;
    }

    async function fetchSample() {
      setIsLoadingSample(true);
      try {
        const data = await windowCache.fetchSample(sampleIdx, selectedStation, sampleIdx, selectedConfig);
        if (isMounted) {
          setSampleData(data);
          setSampleError(null);
          windowCache.preloadNeighbors(sampleIdx, selectedStation, totalWindowCount, selectedConfig);
        }
      } catch (err) {
        if (isMounted) {
          setSampleData(null);
          setSampleError({
            message: err?.message || `Sample ${sampleIdx} unavailable.`,
            status: err?.status || 0,
            detail: err?.data?.detail || null
          });
        }
      } finally {
        if (isMounted) {
          setIsLoadingSample(false);
        }
      }
    }
    fetchSample();
    return () => {
      isMounted = false;
    };
  }, [sampleIdx, selectedStation, selectedConfig, totalWindowCount]);

  const handleRunLiveImpute = async () => {
    setLiveLoading(true);
    setLiveStep('Checking backend model capability...');
    try {
      const res = await api.liveImpute({
        sampleIdx,
        missingRate: liveRate,
        mechanism: liveMechanism,
        seed: liveSeed,
        station: selectedStation
      });
      setLiveStep('Complete');
      setLiveResult(res);
    } catch (err) {
      setLiveResult(null);
      setLiveStep(err?.message || 'Model not implemented. Available after Phase 4C-0.');
    } finally {
      setLiveLoading(false);
    }
  };

  const channelObj = useMemo(() => {
    return CANONICAL_CHANNELS.find(c => c.name === targetPollutant || c.label === targetPollutant) || CANONICAL_CHANNELS[0];
  }, [targetPollutant]);
  const channelUnit = channelObj?.unit || 'µg/m³';

  const chartData = useMemo(() => {
    if (!sampleData?.hours) return [];
    const pData = sampleData?.pollutants?.[targetPollutant];
    return sampleData.hours.map((hour, i) => {
      const isObs = pData?.observed_mask?.[i] === 1;
      const isEval = pData?.eval_mask?.[i] === 1;
      const rawActual = pData?.actual?.[i];
      const actualVal = rawActual !== null && rawActual !== undefined && Number.isFinite(rawActual) ? rawActual : null;
      const rawTimestamp = sampleData.timestamps?.[i] || '';
      const clockTime = rawTimestamp.includes(' ') ? rawTimestamp.split(' ')[1] : `H${hour}`;
      const datePart = rawTimestamp.includes(' ') ? rawTimestamp.split(' ')[0] : '';

      return {
        hour: clockTime,
        time: clockTime,
        timeIndex: i,
        stepOffset: `+${i}h`,
        date: datePart,
        timestamp: rawTimestamp,
        unit: channelUnit,
        pollutantName: targetPollutant,
        actual: actualVal,
        observed: isObs && actualVal !== null ? actualVal : null,
        hiddenTarget: isEval && actualVal !== null ? actualVal : null,
        naturalMissing: !isObs ? 0 : null,
        isNaturalMissing: !isObs,
        transformer: pData?.transformer?.[i] ?? null,
        linear: pData?.linear?.[i] ?? null,
        knn: pData?.knn?.[i] ?? null,
        mlp: pData?.mlp?.[i] ?? null
      };
    });
  }, [sampleData, targetPollutant, channelUnit]);

  const gridStroke = isDark ? 'rgba(255, 255, 255, 0.08)' : '#e2e8f0';
  const axisStroke = isDark ? '#71717a' : '#94a3b8';

  const curveSeries = useMemo(() => [
    { key: 'observed', label: 'Observed Points', dotColor: 'bg-blue-500', activeStyle: isDark ? 'bg-blue-950/60 text-blue-300 border-blue-800' : 'bg-blue-50 text-blue-700 border-blue-200 shadow-xs' },
    { key: 'groundTruth', label: 'Ground Truth Line', dotColor: isDark ? 'bg-zinc-200' : 'bg-slate-900', activeStyle: isDark ? 'bg-zinc-800 text-zinc-100 border-zinc-700' : 'bg-slate-900 text-white border-slate-900 shadow-xs' },
    { key: 'hiddenTarget', label: 'Natural Missing Dropout', dotColor: 'bg-red-500', activeStyle: isDark ? 'bg-red-950/60 text-red-300 border-red-800' : 'bg-red-50 text-red-700 border-red-200 shadow-xs' },
    { key: 'transformer', label: 'HK CTDI (Phase 4C-0)', dotColor: 'bg-emerald-500', activeStyle: isDark ? 'bg-emerald-950/60 text-emerald-300 border-emerald-800 font-bold' : 'bg-emerald-50 text-emerald-800 border-emerald-300 font-bold shadow-xs' },
    { key: 'linear', label: 'Linear Baseline (Phase 4C-0)', dotColor: 'bg-amber-500', activeStyle: isDark ? 'bg-amber-950/60 text-amber-300 border-amber-800' : 'bg-amber-50 text-amber-800 border-amber-300 shadow-xs' },
    { key: 'knn', label: 'Spatial KNN (Phase 4C-0)', dotColor: 'bg-purple-500', activeStyle: isDark ? 'bg-purple-950/60 text-purple-300 border-purple-800' : 'bg-purple-50 text-purple-700 border-purple-200' },
    { key: 'mlp', label: 'MLP Baseline (Phase 4C-0)', dotColor: 'bg-cyan-500', activeStyle: isDark ? 'bg-cyan-950/60 text-cyan-300 border-cyan-800' : 'bg-cyan-50 text-cyan-700 border-cyan-200' }
  ], [isDark]);

  const viewTitles = {
    dashboard: 'Dashboard',
    explorer: '24h Concentration Trajectory',
    multigrid: 'Multi-Pollutant Workspace',
    scoreboard: 'Benchmark Suite',
    station: 'Station Geographical Profile',
    data_explorer: 'Data Explorer',
    sandbox: 'Live Imputation Workspace',
    comparison: 'Model Comparison',
    experiments: 'Experiment History',
    settings: 'Settings',
    model_config: 'Model Architecture & Configuration'
  };

  const [isContentScrolled, setIsContentScrolled] = useState(false);
  const [activeSection, setActiveSection] = useState(null);
  const mainContentRef = useRef(null);

  const handleContentScroll = useCallback((e) => {
    const container = e.currentTarget;
    const scrollTop = container.scrollTop;
    const scrolled = scrollTop > 4;
    setIsContentScrolled(prev => (prev !== scrolled ? scrolled : prev));

    if (currentTab === 'dashboard') {
      setActiveSection(prev => (prev !== null ? null : prev));
      return;
    }

    const sectionElements = container.querySelectorAll('[data-section-title]');
    if (!sectionElements || sectionElements.length === 0) {
      setActiveSection(prev => (prev !== null ? null : prev));
      return;
    }

    const containerRect = container.getBoundingClientRect();
    const threshold = Math.max(48, window.innerHeight * 0.06);

    let currentActive = null;
    for (let i = 0; i < sectionElements.length; i++) {
      const el = sectionElements[i];
      const isHeading = el.hasAttribute('data-section-heading');
      const rect = el.getBoundingClientRect();
      const relativeTop = rect.top - containerRect.top;

      if (relativeTop <= threshold) {
        if (isHeading) {
          el.style.opacity = '0';
          el.style.pointerEvents = 'none';
        }
        currentActive = {
          id: el.getAttribute('data-section-id') || `sec-${i}`,
          title: el.getAttribute('data-section-title'),
          iconName: el.getAttribute('data-section-icon') || null
        };
      } else if (isHeading) {
        el.style.opacity = '1';
        el.style.pointerEvents = 'auto';
      }
    }

    setActiveSection(prev => {
      if (!prev && !currentActive) return null;
      if (prev && currentActive && prev.id === currentActive.id && prev.title === currentActive.title) {
        return prev;
      }
      return currentActive;
    });
  }, [currentTab]);

  const handleSelectTab = (tabId) => {
    if (tabId === 'model_config') {
      setIsModelConfigOpen(true);
    } else {
      setCurrentTab(tabId);
      setActiveSection(null);
      if (mainContentRef.current) {
        mainContentRef.current.scrollTop = 0;
        const els = mainContentRef.current.querySelectorAll('[data-section-heading]');
        els.forEach(el => {
          el.style.opacity = '1';
          el.style.pointerEvents = 'auto';
        });
      }
      setIsContentScrolled(false);
    }
  };

  const handleDrillDownToPollutant = (pollutant) => {
    setTargetPollutant(pollutant);
    setCurrentTab('explorer');
    setActiveSection(null);
    if (mainContentRef.current) {
      mainContentRef.current.scrollTop = 0;
      const els = mainContentRef.current.querySelectorAll('[data-section-heading]');
      els.forEach(el => {
        el.style.opacity = '1';
        el.style.pointerEvents = 'auto';
      });
    }
    setIsContentScrolled(false);
  };

  return (
    <div className="h-screen w-screen overflow-hidden bg-slate-50 dark:bg-[#050505] text-slate-900 dark:text-zinc-100 flex font-sans transition-colors duration-200 select-none">
      {!isPresentationMode && (
        <Sidebar
          currentTab={currentTab}
          onSelectTab={handleSelectTab}
          isCollapsed={isSidebarCollapsed}
          onToggleCollapse={toggleSidebar}
          onOpenSearch={() => setIsSearchOpen(true)}
          onOpenHelp={() => setIsHelpOpen(true)}
        />
      )}

      <div className="flex-1 min-w-0 h-full overflow-hidden relative">
        <main
          ref={mainContentRef}
          onScroll={handleContentScroll}
          className="h-full overflow-y-auto px-4 pb-6 sm:px-6 sm:pb-6 space-y-4 min-h-0 bg-transparent"
        >
          <TopNavbar
            currentViewTitle={viewTitles[currentTab] || 'Analytics Studio'}
            currentStation={selectedStation}
            stations={stations}
            onSelectStation={handleSelectStation}
            selectedConfig={selectedConfig}
            configurations={configurations}
            onSelectConfig={handleSelectConfig}
            backendOnline={backendOnline}
            runtimeFramework={healthInfo?.framework || metadata?.runtime_framework || 'Unavailable'}
            theme={theme}
            onToggleTheme={toggleTheme}
            onOpenExport={() => setIsExportOpen(true)}
            isSidebarCollapsed={isSidebarCollapsed}
            onToggleSidebar={toggleSidebar}
            onOpenSearch={() => setIsSearchOpen(true)}
            isScrolled={isContentScrolled}
            activeSection={activeSection}
            isDashboard={currentTab === 'dashboard'}
          />

          <div key={currentTab} className="motion-page-enter">
            {currentTab === 'dashboard' && (
              <div className="space-y-6">
                <KpiRow selectedConfig={selectedConfig} activeChannelCount={activeChannelsList.length} />

                <TrajectoryExplorerView
                  isDashboard={true}
                  sampleIdx={sampleIdx}
                  setSampleIdx={setSampleIdx}
                  maxSamples={totalWindowCount}
                  targetPollutant={targetPollutant}
                  setTargetPollutant={setTargetPollutant}
                  pollutants={availableChannels}
                  activeChannels={activeChannelsList}
                  selectedConfig={selectedConfig}
                  selectedStation={selectedStation}
                  sampleData={sampleData}
                  sampleError={sampleError}
                  chartData={chartData}
                  visibleModels={visibleModels}
                  setVisibleModels={setVisibleModels}
                  curveSeries={curveSeries}
                  isDark={isDark}
                  gridStroke={gridStroke}
                  axisStroke={axisStroke}
                  isLoading={isLoadingSample}
                />
                <BenchmarkView
                  isDashboard={true}
                  metrics={metrics}
                  isDark={isDark}
                  gridStroke={gridStroke}
                  axisStroke={axisStroke}
                />
              </div>
            )}

            {currentTab === 'explorer' && (
              <TrajectoryExplorerView
                sampleIdx={sampleIdx}
                setSampleIdx={setSampleIdx}
                maxSamples={totalWindowCount}
                targetPollutant={targetPollutant}
                setTargetPollutant={setTargetPollutant}
                pollutants={availableChannels}
                activeChannels={activeChannelsList}
                selectedConfig={selectedConfig}
                selectedStation={selectedStation}
                sampleData={sampleData}
                sampleError={sampleError}
                chartData={chartData}
                visibleModels={visibleModels}
                setVisibleModels={setVisibleModels}
                curveSeries={curveSeries}
                isDark={isDark}
                gridStroke={gridStroke}
                axisStroke={axisStroke}
                isLoading={isLoadingSample}
              />
            )}

            {currentTab === 'multigrid' && (
              <MultiPollutantView
                sampleData={sampleData}
                sampleError={sampleError}
                pollutants={availableChannels}
                activeChannels={activeChannelsList}
                selectedConfig={selectedConfig}
                sampleIdx={sampleIdx}
                onDrillDown={handleDrillDownToPollutant}
                isDark={isDark}
                gridStroke={gridStroke}
                axisStroke={axisStroke}
              />
            )}

            {currentTab === 'scoreboard' && (
              <BenchmarkView
                metrics={metrics}
                isDark={isDark}
                gridStroke={gridStroke}
                axisStroke={axisStroke}
              />
            )}

            {currentTab === 'station' && (
              <StationAnalysisView
                metadata={metadata}
                stations={stations}
                selectedStation={selectedStation}
                onSelectStation={handleSelectStation}
                sampleIdx={sampleIdx}
                pollutantMetrics={pollutantMetrics}
                onNavigateToTab={handleSelectTab}
                isDark={isDark}
                gridStroke={gridStroke}
                axisStroke={axisStroke}
              />
            )}

            {currentTab === 'data_explorer' && (
              <DataExplorerView
                sampleData={sampleData}
                sampleError={sampleError}
                sampleIdx={sampleIdx}
                pollutants={availableChannels}
                activeChannelsList={activeChannelsList}
                selectedConfig={selectedConfig}
                stationName={metadata?.station || selectedStation}
                isDark={isDark}
                gridStroke={gridStroke}
                axisStroke={axisStroke}
              />
            )}

            {currentTab === 'sandbox' && (
              <LiveImputationView
                sampleIdx={sampleIdx}
                liveRate={liveRate}
                setLiveRate={setLiveRate}
                liveMechanism={liveMechanism}
                setLiveMechanism={setLiveMechanism}
                liveSeed={liveSeed}
                setLiveSeed={setLiveSeed}
                liveResult={liveResult}
                liveLoading={liveLoading}
                liveStep={liveStep}
                onRunLiveImpute={handleRunLiveImpute}
                targetPollutant={targetPollutant}
                setTargetPollutant={setTargetPollutant}
                pollutants={['PM2.5', 'PM10', 'NO2', 'SO2', 'O3']}
                selectedStation={selectedStation}
                capabilities={capabilities}
                framework={healthInfo?.framework || 'PyTorch'}
                checkpoint={null}
                isDark={isDark}
                gridStroke={gridStroke}
                axisStroke={axisStroke}
              />
            )}

            {currentTab === 'comparison' && (
              <ModelComparisonLabView
                capabilities={capabilities}
                isDark={isDark}
                gridStroke={gridStroke}
                axisStroke={axisStroke}
              />
            )}

            {currentTab === 'experiments' && (
              <ExperimentHistoryView
                experiments={experiments}
              />
            )}

            {currentTab === 'settings' && (
              <SettingsView
                theme={theme}
                onToggleTheme={toggleTheme}
                isSidebarCollapsed={isSidebarCollapsed}
                onToggleSidebar={toggleSidebar}
                selectedConfig={selectedConfig}
                onSelectConfig={handleSelectConfig}
                metadata={metadata}
                onOpenModelModal={() => setIsModelConfigOpen(true)}
                onNavigateToTab={handleSelectTab}
              />
            )}
          </div>
        </main>
      </div>

      <GlobalSearchModal
        isOpen={isSearchOpen}
        onClose={() => setIsSearchOpen(false)}
        onSelectPollutant={setTargetPollutant}
        onSelectSample={setSampleIdx}
        onSelectTab={setCurrentTab}
        metadata={metadata}
      />

      <ExportModal
        isOpen={isExportOpen}
        onClose={() => setIsExportOpen(false)}
        sampleIdx={sampleIdx}
        targetPollutant={targetPollutant}
        station={metadata?.station || selectedStation || 'Central / Western'}
        dataset={metadata?.dataset || 'CTDI Air Pollution Training Dataset v1.0'}
        chartData={chartData}
        metrics={metrics}
      />

      <ModelConfigModal
        isOpen={isModelConfigOpen}
        onClose={() => setIsModelConfigOpen(false)}
        modelConfig={modelConfig}
      />

      <HelpModal
        isOpen={isHelpOpen}
        onClose={() => setIsHelpOpen(false)}
        onNavigateToSettings={() => {
          setIsHelpOpen(false);
          setCurrentTab('settings');
        }}
      />
    </div>
  );
}
