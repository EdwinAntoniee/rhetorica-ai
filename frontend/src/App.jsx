import React, { Suspense, lazy, useEffect, useState } from 'react';
import AmbientAcousticCanvas from '@/components/AmbientAcousticCanvas';
import LandingPage from '@/components/LandingPage';
import SetupPanel from '@/components/SetupPanel';
import LiveInterview from '@/components/LiveInterview';
import {
  STORAGE_KEYS,
  loadFromSessionStorage,
  saveToSessionStorage,
} from '@/lib/rhetoricMetrics';

const PostSessionReport = lazy(() => import('@/components/PostSessionReport'));

export default function App() {
  const [phase, setPhase] = useState('landing'); // 'landing' | 'setup' | 'live' | 'report'
  const [sessionConfig, setSessionConfig] = useState(() =>
    loadFromSessionStorage(STORAGE_KEYS.CONFIG, null)
  );
  const [lastReport, setLastReport] = useState(() =>
    loadFromSessionStorage(STORAGE_KEYS.REPORT, null)
  );

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'auto' });
  }, [phase]);

  const handleStartSession = (config) => {
    setSessionConfig(config);
    saveToSessionStorage(STORAGE_KEYS.CONFIG, config);
    setPhase('live');
  };

  const handleCompleteSession = (report) => {
    setLastReport(report);
    saveToSessionStorage(STORAGE_KEYS.REPORT, report);
    setPhase('report');
  };

  let screen = null;
  if (phase === 'setup') {
    screen = (
      <SetupPanel
        initialConfig={sessionConfig}
        onBack={() => setPhase('landing')}
        onStartSession={handleStartSession}
      />
    );
  } else if (phase === 'live' && sessionConfig?.questions?.length > 0) {
    screen = (
      <LiveInterview
        config={sessionConfig}
        onBackToSetup={() => setPhase('setup')}
        onCompleteSession={handleCompleteSession}
      />
    );
  } else if (phase === 'report' && lastReport) {
    screen = (
      <Suspense
        fallback={
          <div className="relative z-10 min-h-[100dvh] flex items-center justify-center font-label text-[14px] font-bold text-primary">
            Menyiapkan Dashboard Rapor Retorika...
          </div>
        }
      >
        <PostSessionReport
          report={lastReport}
          onStartNewPractice={() => setPhase('setup')}
          onBackHome={() => setPhase('landing')}
        />
      </Suspense>
    );
  } else {
    screen = (
      <LandingPage
        onStartSetup={() => setPhase('setup')}
        onOpenLastReport={() => lastReport && setPhase('report')}
        hasSavedReport={Boolean(lastReport)}
      />
    );
  }

  return (
    <>
      <AmbientAcousticCanvas />
      {screen}
    </>
  );
}
