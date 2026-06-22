import React, { useState, useRef, useEffect } from 'react';
import axios from 'axios';
import { 
  Upload, Play, Pause, FileText, Download, Activity, Video, Scale, RefreshCw, BarChart2, AlertTriangle, Trash2
} from 'lucide-react';

const API_BASE = 'http://localhost:8000/api';

export default function App() {
  const [loading, setLoading] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [progress, setProgress] = useState(0);
  const [videoId, setVideoId] = useState(null);
  const [metadata, setMetadata] = useState(null);
  const [conversionStatus, setConversionStatus] = useState('');
  const [videoPreviewFailed, setVideoPreviewFailed] = useState(false);
  
  const [dragActive, setDragActive] = useState(false);
  
  const [calibrationPoints, setCalibrationPoints] = useState([]);
  const [draggedPointId, setDraggedPointId] = useState(null);
  const [newVolume, setNewVolume] = useState('');
  const [tempY, setTempY] = useState(null);

  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const videoRef = useRef(null);
  const wasDraggingRef = useRef(false);

  const [results, setResults] = useState(null);
  const [measurements, setMeasurements] = useState([]);
  const [selectedBubbleId, setSelectedBubbleId] = useState('all');
  
  const [activeTab, setActiveTab] = useState('calibration');
  const [errorMsg, setErrorMsg] = useState('');
  
  const calibrationContainerRef = useRef(null);
  const fileInputRef = useRef(null);

  const triggerTranscoding = async (vidId) => {
    setConversionStatus('Converting');
    setLoading(true);
    setErrorMsg('');
    try {
      const response = await axios.post(`${API_BASE}/transcode`, { video_id: vidId });
      if (response.data.status === 'success') {
        setVideoId(response.data.video_id);
        setMetadata(response.data.metadata);
        setCalibrationPoints([]);
        setResults(null);
        setMeasurements([]);
        setSelectedBubbleId('all');
        setActiveTab('calibration');
        setConversionStatus('Complete');
        setVideoPreviewFailed(false);
      } else {
        setConversionStatus('Failed');
        setErrorMsg('Video Codec Unsupported: Transcoding failed. The video file is corrupt or unreadable.');
      }
    } catch (err) {
      console.error(err);
      setConversionStatus('Failed');
      setErrorMsg(err.response?.data?.detail || 'Video Codec Unsupported: Transcoding failed. The video file is corrupt or unreadable.');
    } finally {
      setLoading(false);
    }
  };

  const loadSampleVideo = async () => {
    setLoading(true);
    setErrorMsg('');
    setVideoPreviewFailed(false);
    setConversionStatus('');
    try {
      const response = await axios.post(`${API_BASE}/load-sample`);
      setVideoId(response.data.video_id);
      setMetadata(response.data.metadata);
      
      if (response.data.detected_markings) {
        const pts = response.data.detected_markings.map((mark, idx) => ({
          id: `sample-mark-${idx}`,
          y: mark.y,
          volume: mark.volume
        }));
        setCalibrationPoints(pts);
      } else {
        setCalibrationPoints([]);
      }
      
      if (response.data.results && response.data.measurements) {
        setResults(response.data.results);
        setMeasurements(response.data.measurements);
        setSelectedBubbleId('all');
        setActiveTab('dashboard');
      } else {
        setResults(null);
        setMeasurements([]);
        setSelectedBubbleId('all');
        setActiveTab('calibration');
      }
    } catch (err) {
      console.error(err);
      setErrorMsg('Failed to load sample video.');
    } finally {
      setLoading(false);
    }
  };

  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === "dragenter" || e.type === "dragover") {
      setDragActive(true);
    } else if (e.type === "dragleave") {
      setDragActive(false);
    }
  };

  const handleDrop = async (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);

    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      const file = e.dataTransfer.files[0];
      const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
      if (!['.mp4', '.mov', '.avi'].includes(ext)) {
        setErrorMsg('Unsupported video format. Please upload MP4, MOV, or AVI.');
        return;
      }

      const formData = new FormData();
      formData.append('file', file);

      setLoading(true);
      setErrorMsg('');
      setVideoPreviewFailed(false);
      setConversionStatus('');
      try {
        const response = await axios.post(`${API_BASE}/upload`, formData, {
          headers: { 'Content-Type': 'multipart/form-data' }
        });
        if (response.data.status === 'transcoding_required') {
          await triggerTranscoding(response.data.video_id);
        } else {
          setVideoId(response.data.video_id);
          setMetadata(response.data.metadata);
          setCalibrationPoints([]);
          setResults(null);
          setMeasurements([]);
          setSelectedBubbleId('all');
          setActiveTab('calibration');
        }
      } catch (err) {
        console.error(err);
        setErrorMsg(err.response?.data?.detail || 'Failed to upload video.');
      } finally {
        setLoading(false);
      }
    }
  };

  const handleFileUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    const formData = new FormData();
    formData.append('file', file);

    setLoading(true);
    setErrorMsg('');
    setVideoPreviewFailed(false);
    setConversionStatus('');
    try {
      const response = await axios.post(`${API_BASE}/upload`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
      });
      if (response.data.status === 'transcoding_required') {
        await triggerTranscoding(response.data.video_id);
      } else {
        setVideoId(response.data.video_id);
        setMetadata(response.data.metadata);
        setCalibrationPoints([]);
        setResults(null);
        setMeasurements([]);
        setSelectedBubbleId('all');
        setActiveTab('calibration');
      }
    } catch (err) {
      console.error(err);
      setErrorMsg(err.response?.data?.detail || 'Failed to upload video.');
    } finally {
      setLoading(false);
    }
  };

  const handleCanvasClick = (e) => {
    if (draggedPointId !== null || wasDraggingRef.current || !metadata || !calibrationContainerRef.current) return;
    const rect = calibrationContainerRef.current.getBoundingClientRect();
    const clickY = e.clientY - rect.top;
    const scaleY = (metadata.height * clickY) / rect.height;
    setTempY(Math.round(scaleY));
  };

  const addCalibrationPoint = () => {
    if (tempY === null || newVolume === '') return;
    const vol = parseFloat(newVolume);
    if (isNaN(vol)) return;

    const newPoint = {
      id: `manual-${Date.now()}-${Math.random()}`,
      y: tempY,
      volume: vol
    };

    setCalibrationPoints(prev => [...prev, newPoint]);
    setTempY(null);
    setNewVolume('');
  };

  const handleResetCalibration = () => {
    setCalibrationPoints([]);
    setTempY(null);
    setNewVolume('');
  };

  const handleMouseDown = (id, e) => {
    setDraggedPointId(id);
    wasDraggingRef.current = false;
    e.stopPropagation();
  };

  const handleMouseMove = (e) => {
    if (draggedPointId === null || !metadata || !calibrationContainerRef.current) return;
    wasDraggingRef.current = true;
    const rect = calibrationContainerRef.current.getBoundingClientRect();
    const clientY = e.clientY - rect.top;
    const clampedY = Math.max(0, Math.min(rect.height, clientY));
    const scaleY = (metadata.height * clampedY) / rect.height;

    setCalibrationPoints(prev => 
      prev.map(pt => pt.id === draggedPointId ? { ...pt, y: Math.round(scaleY) } : pt)
    );
  };

  const handleMouseUp = () => {
    setDraggedPointId(null);
    setTimeout(() => {
      wasDraggingRef.current = false;
    }, 100);
  };

  useEffect(() => {
    if (draggedPointId !== null) {
      window.addEventListener('mousemove', handleMouseMove);
      window.addEventListener('mouseup', handleMouseUp);
    }
    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, [draggedPointId, metadata]);

  const handleTimeUpdate = () => {
    if (videoRef.current) {
      setCurrentTime(videoRef.current.currentTime);
    }
  };

  const handleLoadedMetadata = () => {
    if (videoRef.current) {
      setDuration(videoRef.current.duration);
    }
  };

  const togglePlay = () => {
    if (videoRef.current) {
      if (isPlaying) {
        videoRef.current.pause();
      } else {
        videoRef.current.play();
      }
      setIsPlaying(!isPlaying);
    }
  };

  const handleScrub = (e) => {
    const time = parseFloat(e.target.value);
    setCurrentTime(time);
    if (videoRef.current) {
      videoRef.current.currentTime = time;
    }
  };

  const runAnalysis = async () => {
    if (!videoId || calibrationPoints.length < 2) {
      setErrorMsg('Calibration Missing: Please calibrate at least two vertical points (bottom and top).');
      return;
    }

    setAnalyzing(true);
    setProgress(0);
    setErrorMsg('');

    const pollInterval = setInterval(async () => {
      try {
        const response = await axios.get(`${API_BASE}/progress/${videoId}`);
        setProgress(response.data.progress);
      } catch (err) {
        console.error(err);
      }
    }, 450);

    try {
      const sortedPts = [...calibrationPoints].sort((a, b) => a.volume - b.volume);
      const response = await axios.post(`${API_BASE}/analyze`, {
        video_id: videoId,
        calibration_points: sortedPts.map(pt => ({ y: pt.y, volume: pt.volume }))
      });
      clearInterval(pollInterval);
      setProgress(100);
      setResults(response.data.results);
      setMeasurements(response.data.measurements);
      setSelectedBubbleId('all');
      setActiveTab('dashboard');
    } catch (err) {
      clearInterval(pollInterval);
      console.error(err);
      setErrorMsg(err.response?.data?.detail || 'Analysis Failed: The analysis pipeline encountered an error. Please try uploading a different video format or recalibrating the markers.');
    } finally {
      setAnalyzing(false);
    }
  };

  const downloadExcel = () => {
    if (!videoId) return;
    window.open(`${API_BASE}/export/xlsx/${videoId}`, '_blank');
  };

  const exportPDF = async () => {
    if (!videoId || !results || !metadata || calibrationPoints.length < 2) return;
    setLoading(true);
    try {
      const sortedPts = [...calibrationPoints].sort((a, b) => a.volume - b.volume);
      const response = await axios.post(
        `${API_BASE}/export/pdf`,
        {
          video_id: videoId,
          metadata: metadata,
          results: results,
          calibration_points: sortedPts.map(pt => ({ y: pt.y, volume: pt.volume })),
          chart_images: null
        },
        { responseType: 'blob' }
      );
      
      const blob = new Blob([response.data], { type: 'application/pdf' });
      const link = document.createElement('a');
      link.href = window.URL.createObjectURL(blob);
      link.download = `Flow_Rate_Report_${videoId.slice(0, 8)}.pdf`;
      link.click();
    } catch (err) {
      console.error(err);
      setErrorMsg('Failed to export PDF report.');
    } finally {
      setLoading(false);
    }
  };

  const displayStats = (() => {
    if (!results) return { flow_rate_lpm: 0, flow_rate_ml_s: 0, r_squared: 0, status: 'No Data' };
    if (selectedBubbleId === 'all') {
      return {
        flow_rate_lpm: results.flow_rate_lpm,
        flow_rate_ml_s: results.flow_rate_ml_s,
        r_squared: results.r_squared,
        status: results.status
      };
    }
    const bubble = results.bubbles?.find(b => String(b.id) === selectedBubbleId);
    return bubble ? {
      flow_rate_lpm: bubble.flow_rate_lpm,
      flow_rate_ml_s: bubble.flow_rate_ml_s,
      r_squared: bubble.r_squared,
      status: bubble.status
    } : {
      flow_rate_lpm: results.flow_rate_lpm,
      flow_rate_ml_s: results.flow_rate_ml_s,
      r_squared: results.r_squared,
      status: results.status
    };
  })();

  const filteredMeasurements = selectedBubbleId === 'all'
    ? measurements
    : measurements.filter(m => String(m.bubble_id) === selectedBubbleId || (!m.detected && m.bubble_id === null));

  const activeMeasurements = filteredMeasurements.filter(m => m.detected);

  return (
    <div className="flex flex-col min-h-screen bg-slate-950 text-slate-100 font-sans">
      <header className="flex items-center justify-between px-6 py-4 bg-slate-900 border-b border-slate-880 shadow-md">
        <div className="flex items-center space-x-3">
          <Activity className="h-6 w-6 text-emerald-400 animate-pulse" />
          <span className="text-lg font-bold tracking-tight text-white">Smart Vision Flow Rate Analyzer</span>
        </div>
        <div className="flex items-center space-x-2">
          {videoId && (
            <button 
              onClick={() => {
                setVideoId(null);
                setMetadata(null);
                setCalibrationPoints([]);
                setTempY(null);
                setResults(null);
                setMeasurements([]);
                setSelectedBubbleId('all');
                setActiveTab('calibration');
                setConversionStatus('');
                setVideoPreviewFailed(false);
                setErrorMsg('');
              }}
              className="px-3 py-1.5 text-xs font-semibold text-slate-300 hover:text-white bg-slate-800 hover:bg-slate-700 rounded-lg transition"
            >
              Reset
            </button>
          )}
        </div>
      </header>

      <main className="flex-1 flex flex-col md:flex-row p-6 gap-6">
        {!videoId ? (
          <div 
            onDragEnter={handleDrag}
            onDragLeave={handleDrag}
            onDragOver={handleDrag}
            onDrop={handleDrop}
            className={`flex-1 flex flex-col items-center justify-center border-2 border-dashed rounded-2xl p-12 max-w-4xl mx-auto w-full transition-all duration-200 ${
              dragActive 
                ? 'border-emerald-500 bg-emerald-950/10 shadow-lg shadow-emerald-500/5 scale-[1.01]' 
                : 'border-slate-880 bg-slate-900/50'
            }`}
          >
            {conversionStatus === 'Converting' ? (
              <div className="flex flex-col items-center justify-center text-center p-6">
                <RefreshCw className="h-16 w-16 mb-4 text-amber-400 animate-spin" />
                <h2 className="text-xl font-bold text-white mb-2">Video codec unsupported. Converting automatically.</h2>
                <p className="text-sm text-slate-400 mb-6 max-w-md">
                  Converting container and stream formats to standard H.264 MP4 for web browser compatibility...
                </p>
                <div className="w-full bg-slate-800 rounded-full h-2 max-w-[240px] overflow-hidden">
                  <div className="bg-amber-500 h-full w-full animate-pulse rounded-full" />
                </div>
              </div>
            ) : (
              <>
                <Video className={`h-16 w-16 mb-4 transition ${dragActive ? 'text-emerald-400 scale-110' : 'text-slate-500'}`} />
                <h2 className="text-xl font-semibold text-white mb-2">Upload Bubble Flow Meter Video</h2>
                <p className="text-sm text-slate-400 mb-6 text-center max-w-md">
                  Drag and drop your video file here, or select an option below. Supported formats: MP4, MOV, AVI.
                </p>
                <div className="flex flex-col sm:flex-row gap-4 w-full justify-center">
                  <input 
                    type="file" 
                    ref={fileInputRef}
                    onChange={handleFileUpload}
                    accept=".mp4,.mov,.avi"
                    className="hidden"
                  />
                  <button 
                    onClick={() => fileInputRef.current.click()}
                    disabled={loading}
                    className="px-5 py-3 bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 text-slate-950 font-bold rounded-xl shadow-lg shadow-emerald-500/20 hover:scale-[1.02] active:scale-95 transition flex items-center justify-center space-x-2"
                  >
                    {loading ? <RefreshCw className="h-5 w-5 animate-spin" /> : <Upload className="h-5 w-5" />}
                    <span>Select Video File</span>
                  </button>
                  <button 
                    onClick={loadSampleVideo}
                    disabled={loading}
                    className="px-5 py-3 bg-slate-800 hover:bg-slate-700 disabled:opacity-50 text-white font-bold rounded-xl border border-slate-700 hover:scale-[1.02] active:scale-95 transition flex items-center justify-center space-x-2"
                  >
                    <Play className="h-5 w-5 text-emerald-400" />
                    <span>Load Sample Video</span>
                  </button>
                </div>
                {errorMsg && (
                  <div className="mt-6 p-4 bg-red-950/40 border border-red-900 text-red-400 rounded-xl flex items-center space-x-2 text-sm">
                    <AlertTriangle className="h-5 w-5 flex-shrink-0" />
                    <span>{errorMsg}</span>
                  </div>
                )}
              </>
            )}
          </div>
        ) : (
          <>
            <aside className="w-full md:w-80 flex-shrink-0 flex flex-col gap-6">
              <div className="bg-slate-900 border border-slate-880 rounded-xl p-5 shadow-lg">
                <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-4 flex items-center space-x-2">
                  <Video className="h-4 w-4 text-emerald-400" />
                  <span>Video Metadata</span>
                </h3>
                {metadata && (
                  <dl className="grid grid-cols-2 gap-4 text-sm">
                    <div className="col-span-2">
                      <dt className="text-slate-500 text-xs">File Name</dt>
                      <dd className="font-semibold text-slate-200 truncate">{metadata.filename || 'sample.mp4'}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-500 text-xs">Resolution</dt>
                      <dd className="font-semibold text-slate-200">{metadata.width}x{metadata.height}</dd>
                    </div>
                    <div>
                      <dt className="text-slate-500 text-xs">Duration</dt>
                      <dd className="font-semibold text-slate-200">{metadata.duration}s</dd>
                    </div>
                    <div>
                      <dt className="text-slate-500 text-xs">Frame Rate</dt>
                      <dd className="font-semibold text-slate-200">{metadata.fps} FPS</dd>
                    </div>
                    <div>
                      <dt className="text-slate-500 text-xs">Total Frames</dt>
                      <dd className="font-semibold text-slate-200">{metadata.total_frames}</dd>
                    </div>
                  </dl>
                )}
              </div>

              <div className="bg-slate-900 border border-slate-880 rounded-xl p-5 shadow-lg flex-1 flex flex-col min-h-[400px]">
                <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-3 flex items-center space-x-2">
                  <Scale className="h-4 w-4 text-emerald-400" />
                  <span>Tube Calibration</span>
                </h3>
                <p className="text-xs text-slate-400 mb-4 leading-relaxed">
                  Click on the video preview to add calibration marks. You can add as many marks as needed (bottom, top, and in-between). Drag lines to adjust position.
                </p>

                {tempY !== null ? (
                  <div className="p-3 bg-slate-950 border border-slate-800 rounded-xl mb-4 text-sm flex flex-col gap-3">
                    <div className="text-slate-300 font-medium">
                      Set volume for mark at <span className="font-mono text-emerald-400">{tempY}px</span>
                    </div>
                    <div className="flex gap-2">
                      <input 
                        type="number" 
                        placeholder="Volume (mL)" 
                        value={newVolume}
                        onChange={(e) => setNewVolume(e.target.value)}
                        className="flex-1 bg-slate-900 border border-slate-800 focus:border-emerald-500 focus:outline-none px-3 py-1.5 rounded-lg text-slate-200"
                        onKeyDown={(e) => { if (e.key === 'Enter') addCalibrationPoint(); }}
                      />
                      <button 
                        onClick={addCalibrationPoint}
                        className="px-3 py-1.5 bg-emerald-500 text-slate-950 font-bold rounded-lg hover:bg-emerald-400 transition"
                      >
                        Save
                      </button>
                      <button 
                        onClick={() => setTempY(null)}
                        className="px-2 py-1.5 bg-slate-800 text-slate-300 rounded-lg hover:bg-slate-700 transition"
                      >
                        Cancel
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="py-2.5 px-3 text-center text-xs text-slate-400 border border-dashed border-slate-800 rounded-xl mb-4">
                    Click video preview to add a calibration mark
                  </div>
                )}

                <div className="flex-1 overflow-y-auto mb-4 space-y-3 pr-1 text-xs">
                  {(() => {
                    const sortedPoints = [...calibrationPoints].sort((a, b) => a.volume - b.volume);
                    return (
                      <>
                        {sortedPoints.map((pt, index) => {
                          const isBoundary = index === 0 || index === sortedPoints.length - 1;
                          const label = isBoundary 
                            ? (index === 0 ? "Bottom Mark (Lowest)" : "Top Mark (Highest)") 
                            : `Mid Mark #${index}`;
                          return (
                            <div key={pt.id} className="p-3 bg-slate-950/80 border border-slate-855 hover:border-slate-800 rounded-xl flex flex-col gap-2">
                              <div className="flex items-center justify-between">
                                <span className="font-semibold text-slate-400">{label}</span>
                                <button 
                                  onClick={() => setCalibrationPoints(prev => prev.filter(p => p.id !== pt.id))}
                                  className="p-1 text-slate-500 hover:text-red-400 rounded transition"
                                  title="Delete Mark"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                </button>
                              </div>
                              <div className="flex items-center gap-2">
                                <input 
                                  type="number" 
                                  value={pt.volume} 
                                  onChange={(e) => {
                                    const val = parseFloat(e.target.value);
                                    setCalibrationPoints(prev => prev.map(p => p.id === pt.id ? { ...p, volume: isNaN(val) ? '' : val } : p));
                                  }}
                                  className="w-20 bg-slate-900 border border-slate-800 focus:border-emerald-500 focus:outline-none px-2 py-1 rounded text-slate-200"
                                />
                                <span className="text-slate-400">mL</span>
                                <span className="text-slate-500 font-mono ml-auto">at {pt.y} px</span>
                              </div>
                            </div>
                          );
                        })}

                        {calibrationPoints.length === 0 && (
                          <div className="text-center text-slate-500 italic py-6">
                            No calibration points set yet.
                          </div>
                        )}

                        {calibrationPoints.length >= 2 && (() => {
                          const minPt = sortedPoints[0];
                          const maxPt = sortedPoints[sortedPoints.length - 1];
                          const volSpan = Math.abs(maxPt.volume - minPt.volume);
                          const pxSpan = Math.abs(maxPt.y - minPt.y);
                          const mlPerPx = pxSpan > 0 ? volSpan / pxSpan : 0;
                          return (
                            <div className="p-3 bg-slate-950/40 border border-slate-900/60 rounded-xl space-y-2">
                              <div className="flex justify-between text-slate-400">
                                <span>Total Volume Span:</span>
                                <span className="font-mono text-slate-200 font-semibold">{volSpan.toFixed(1)} mL</span>
                              </div>
                              <div className="flex justify-between text-slate-400">
                                <span>Avg mL per Pixel:</span>
                                <span className="font-mono text-emerald-400 font-semibold">
                                  {mlPerPx.toFixed(4)} mL/px
                                </span>
                              </div>
                            </div>
                          );
                        })()}

                        {calibrationPoints.length > 0 && (
                          <button 
                            onClick={handleResetCalibration}
                            className="w-full py-1.5 bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold rounded-lg transition"
                          >
                            Clear All Marks
                          </button>
                        )}
                      </>
                    );
                  })()}
                </div>

                <button 
                  onClick={runAnalysis}
                  disabled={analyzing || calibrationPoints.length < 2}
                  className="w-full py-3 bg-emerald-500 hover:bg-emerald-400 disabled:opacity-50 disabled:hover:scale-100 text-slate-950 font-bold rounded-xl shadow-lg shadow-emerald-500/20 hover:scale-[1.02] active:scale-95 transition flex items-center justify-center space-x-2"
                >
                  {analyzing ? <RefreshCw className="h-5 w-5 animate-spin" /> : <Play className="h-5 w-5" />}
                  <span>Run Video Analysis</span>
                </button>
              </div>
            </aside>

            <div className="flex-1 flex flex-col gap-6">
              {errorMsg && (
                <div className="p-4 bg-red-950/40 border border-red-900 text-red-400 rounded-xl flex items-start space-x-3 text-sm animate-fade-in z-20">
                  <AlertTriangle className="h-5 w-5 flex-shrink-0 text-red-500 mt-0.5" />
                  <div className="flex-1">
                    <div className="font-bold text-white mb-0.5">
                      {errorMsg.includes('Calibration Missing') 
                        ? 'Calibration Missing' 
                        : errorMsg.includes('Analysis Failed') 
                        ? 'Analysis Failed' 
                        : 'Error Encountered'}
                    </div>
                    <div className="text-slate-300 leading-relaxed">
                      {errorMsg.includes('Calibration Missing') 
                        ? 'Please calibrate at least two vertical points (bottom and top) to map pixel positions to volume readings before running the analysis.'
                        : errorMsg.includes('Analysis Failed')
                        ? 'The analysis pipeline failed. Please try a different video, check for glare, or adjust your calibration markers.'
                        : errorMsg}
                    </div>
                  </div>
                  <button 
                    onClick={() => setErrorMsg('')}
                    className="text-xs text-slate-400 hover:text-white underline font-semibold transition"
                  >
                    Dismiss
                  </button>
                </div>
              )}

              {results && (results.status === 'Bubble Not Detected' || results.status === 'Bubble Tracking Lost') && (
                <div className="p-4 bg-yellow-950/30 border border-yellow-800 text-yellow-400 rounded-xl flex flex-col gap-2 animate-fade-in z-20">
                  <div className="flex items-center space-x-2 text-sm font-bold">
                    <AlertTriangle className="h-5 w-5 flex-shrink-0 text-yellow-500" />
                    <span>{results.status}</span>
                  </div>
                  <p className="text-xs text-slate-300 leading-relaxed">
                    {results.status === 'Bubble Not Detected' 
                      ? 'No bubble contours could be identified in the tube region. Please ensure the video has high contrast, the bubble is clear, and the calibration markers are correctly positioned.'
                      : 'Bubbles were detected but tracking was lost before completion. Make sure there is no lighting glare blocking the bubble path or that the frame rate is sufficient.'
                    }
                  </p>
                </div>
              )}

              {results && (
                <div className="flex bg-slate-900 p-1.5 border border-slate-855 rounded-xl space-x-2">
                  <button 
                    onClick={() => setActiveTab('dashboard')}
                    className={`flex-1 py-2 px-4 rounded-lg font-semibold text-sm transition flex items-center justify-center space-x-2 ${activeTab === 'dashboard' ? 'bg-emerald-500 text-slate-950 shadow-md' : 'text-slate-400 hover:text-white hover:bg-slate-800'}`}
                  >
                    <BarChart2 className="h-4 w-4" />
                    <span>Analysis Dashboard</span>
                  </button>
                  <button 
                    onClick={() => setActiveTab('calibration')}
                    className={`flex-1 py-2 px-4 rounded-lg font-semibold text-sm transition flex items-center justify-center space-x-2 ${activeTab === 'calibration' ? 'bg-emerald-500 text-slate-950 shadow-md' : 'text-slate-400 hover:text-white hover:bg-slate-800'}`}
                  >
                    <Scale className="h-4 w-4" />
                    <span>Calibration View</span>
                  </button>
                </div>
              )}

              {activeTab === 'calibration' ? (
                <div className="flex-1 bg-slate-900 border border-slate-850 rounded-xl p-5 flex flex-col items-center justify-center shadow-lg relative min-h-[400px]">
                  <h3 className="text-sm font-bold text-slate-200 mb-4 self-start flex items-center space-x-2">
                    <Scale className="h-4 w-4 text-emerald-400" />
                    <span>Calibration Setup overlay preview</span>
                  </h3>
                  <div 
                    ref={calibrationContainerRef}
                    onClick={handleCanvasClick}
                    className="relative border border-slate-800 rounded-lg overflow-hidden cursor-crosshair max-w-md w-full aspect-[3/4] bg-slate-950 flex items-center justify-center"
                  >
                    {videoId && !videoPreviewFailed ? (
                      <video
                        ref={videoRef}
                        src={`${API_BASE}/video/original/${videoId}?t=${metadata ? metadata.total_frames : ''}`}
                        className="absolute w-full h-full object-cover select-none"
                        onTimeUpdate={handleTimeUpdate}
                        onLoadedMetadata={handleLoadedMetadata}
                        onError={() => setVideoPreviewFailed(true)}
                        playsInline
                        muted
                      />
                    ) : videoId && videoPreviewFailed ? (
                      <div className="absolute inset-0 bg-red-950/40 border border-red-900/60 flex flex-col items-center justify-center p-6 text-center z-10">
                        <AlertTriangle className="h-12 w-12 text-red-500 mb-2 animate-bounce" />
                        <h4 className="text-red-400 font-bold text-base">Video Preview Generation Failed</h4>
                        <p className="text-slate-400 text-xs mt-1 max-w-[280px]">
                          The browser failed to decode the video container or codec. Let's make sure the video is encoded properly or converted to H.264.
                        </p>
                      </div>
                    ) : null}
                    
                    <svg className="absolute top-0 left-0 w-full h-full select-none z-10">
                      {metadata && (() => {
                        const sortedPoints = [...calibrationPoints].sort((a, b) => a.volume - b.volume);
                        return sortedPoints.map((pt, index) => {
                          const isBoundary = index === 0 || index === sortedPoints.length - 1;
                          const strokeColor = isBoundary 
                            ? (index === 0 ? "#3b82f6" : "#10b981") 
                            : "#c084fc";
                          const circleColor = isBoundary 
                            ? (index === 0 ? "#2563eb" : "#059669") 
                            : "#a855f7";
                          const textColor = isBoundary 
                            ? (index === 0 ? "#60a5fa" : "#34d399") 
                            : "#d8b4fe";
                          const label = isBoundary 
                            ? (index === 0 ? "Bottom Mark" : "Top Mark") 
                            : `Mid Mark #${index}`;

                          return (
                            <g key={pt.id}>
                              <line 
                                x1="0%" 
                                y1={`${(pt.y * 100) / metadata.height}%`} 
                                x2="100%" 
                                y2={`${(pt.y * 100) / metadata.height}%`} 
                                stroke={strokeColor} 
                                strokeWidth="2" 
                                strokeDasharray="4"
                                className="cursor-ns-resize"
                                onMouseDown={(e) => handleMouseDown(pt.id, e)}
                              />
                              <text 
                                x="10" 
                                y={`${(pt.y * 100) / metadata.height - 3}%`} 
                                fill={textColor} 
                                fontSize="10" 
                                fontWeight="bold"
                              >
                                {label}: {pt.volume} mL ({pt.y} px)
                              </text>
                              <circle 
                                cx="95%" 
                                cy={`${(pt.y * 100) / metadata.height}%`} 
                                r="6" 
                                fill={circleColor}
                                className="cursor-ns-resize hover:opacity-80 transition"
                                onMouseDown={(e) => handleMouseDown(pt.id, e)}
                              />
                            </g>
                          );
                        });
                      })()}
                      {tempY !== null && metadata && (
                        <g>
                          <line 
                            x1="0%" 
                            y1={`${(tempY * 100) / metadata.height}%`} 
                            x2="100%" 
                            y2={`${(tempY * 100) / metadata.height}%`} 
                            stroke="#e11d48" 
                            strokeWidth="2"
                          />
                          <text 
                            x="10" 
                            y={`${(tempY * 100) / metadata.height - 3}%`} 
                            fill="#fb7185" 
                            fontSize="10" 
                            fontWeight="bold"
                          >
                            New Mark ({tempY} px)
                          </text>
                        </g>
                      )}
                    </svg>

                    {analyzing && (
                      <div className="absolute inset-0 bg-slate-950/80 backdrop-blur-sm flex flex-col items-center justify-center p-6 z-20">
                        <RefreshCw className="h-10 w-10 text-emerald-400 animate-spin mb-4" />
                        <h4 className="text-white font-bold text-lg mb-2">Analyzing Video Bubble Path</h4>
                        <p className="text-slate-400 text-xs text-center max-w-[260px] mb-6">
                          Running computer vision difference tracking and volumetric mapping.
                        </p>
                        <div className="w-full bg-slate-800 rounded-full h-2.5 max-w-[220px] overflow-hidden mb-2">
                          <div 
                            className="bg-emerald-500 h-2.5 transition-all duration-300 ease-out rounded-full"
                            style={{ width: `${progress}%` }}
                          />
                        </div>
                        <span className="text-emerald-400 font-mono font-bold text-sm">{progress}%</span>
                      </div>
                    )}
                  </div>

                  {videoId && (
                    <div className="w-full max-w-md bg-slate-900 border border-slate-800 rounded-xl p-3 flex items-center gap-3 mt-4 z-20 shadow-md">
                      <button
                        onClick={togglePlay}
                        className="p-2 bg-emerald-500 text-slate-950 rounded-lg hover:bg-emerald-400 transition cursor-pointer"
                        title={isPlaying ? "Pause" : "Play"}
                      >
                        {isPlaying ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
                      </button>
                      <input
                        type="range"
                        min={0}
                        max={duration || 100}
                        step={0.01}
                        value={currentTime}
                        onChange={handleScrub}
                        className="flex-1 accent-emerald-500 h-1 bg-slate-800 rounded-lg appearance-none cursor-pointer"
                      />
                      <span className="text-xs text-slate-400 font-mono select-none">
                        {currentTime.toFixed(2)}s / {(duration || 0).toFixed(2)}s
                      </span>
                    </div>
                  )}
                </div>
              ) : (
                <div className="flex-1 flex flex-col gap-6">
                  {results && (
                    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between bg-slate-900 border border-slate-800 rounded-xl p-4 gap-4 shadow-lg">
                      <div>
                        <h4 className="text-sm font-bold text-slate-200 font-sans">Select Tracking Data View</h4>
                        <p className="text-xs text-slate-500 mt-0.5">Toggle between overall average metrics or specific bubble runs.</p>
                      </div>
                      <div className="flex items-center gap-3">
                        <span className="text-xs text-slate-400 font-semibold uppercase">Bubble Run:</span>
                        <select
                          value={selectedBubbleId}
                          onChange={(e) => setSelectedBubbleId(e.target.value)}
                          className="bg-slate-950 border border-slate-880 text-slate-200 text-sm rounded-lg px-3 py-1.5 focus:outline-none focus:border-emerald-500 cursor-pointer"
                        >
                          <option value="all">Average of All Runs</option>
                          {results.bubbles && results.bubbles.map(b => (
                            <option key={b.id} value={String(b.id)}>Bubble #{b.id} ({b.flow_rate_lpm.toFixed(3)} LPM)</option>
                          ))}
                        </select>
                      </div>
                    </div>
                  )}

                  {results && (
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                      <div className="bg-slate-900 border border-slate-855 rounded-xl p-4 shadow-lg flex flex-col justify-between">
                        <span className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Flow Rate (LPM)</span>
                        <span className="text-xl font-black text-emerald-400 mt-2">{displayStats.flow_rate_lpm.toFixed(4)} LPM</span>
                      </div>
                      <div className="bg-slate-900 border border-slate-855 rounded-xl p-4 shadow-lg flex flex-col justify-between">
                        <span className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Flow Rate (mL/s)</span>
                        <span className="text-xl font-black text-white mt-2">{displayStats.flow_rate_ml_s.toFixed(2)} mL/s</span>
                      </div>
                      <div className="bg-slate-900 border border-slate-855 rounded-xl p-4 shadow-lg flex flex-col justify-between">
                        <span className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">R² Coefficient</span>
                        <span className="text-xl font-black text-blue-400 mt-2">{displayStats.r_squared.toFixed(4)}</span>
                      </div>
                      <div className="bg-slate-900 border border-slate-855 rounded-xl p-4 shadow-lg flex flex-col justify-between">
                        <span className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider">Duration</span>
                        <span className="text-xl font-bold text-slate-200 mt-2">{metadata?.duration?.toFixed(1) || '0.0'}s</span>
                      </div>
                    </div>
                  )}

                  <div className="bg-slate-900 border border-slate-850 rounded-xl p-5 shadow-lg">
                    <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between pb-4 border-b border-slate-855 gap-4 mb-4">
                      <div>
                        <h3 className="text-sm font-bold text-slate-200">Raw Bubble Telemetry Log</h3>
                        <p className="text-xs text-slate-500 mt-1">First 100 valid tracked bubble coordinates and volume measurements.</p>
                      </div>
                      <div className="flex items-center space-x-2">
                        <button 
                          onClick={downloadExcel}
                          className="px-3.5 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold rounded-lg flex items-center space-x-1.5 transition"
                        >
                          <Download className="h-3.5 w-3.5" />
                          <span>Download Excel Lab Sheet</span>
                        </button>
                        <button 
                          onClick={exportPDF}
                          disabled={loading}
                          className="px-3.5 py-2 bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold rounded-lg flex items-center space-x-1.5 transition"
                        >
                          <FileText className="h-3.5 w-3.5 text-emerald-400" />
                          <span>Export PDF Report</span>
                        </button>
                      </div>
                    </div>

                    <div className="overflow-x-auto max-h-[300px] overflow-y-auto">
                      <table className="w-full text-left border-collapse text-xs">
                        <thead>
                          <tr className="bg-slate-950 text-slate-400 uppercase tracking-wider font-semibold border-b border-slate-850">
                            <th className="p-3">Bubble ID</th>
                            <th className="p-3">Time (s)</th>
                            <th className="p-3">Pixel Y</th>
                            <th className="p-3">Volume (mL)</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-850">
                          {activeMeasurements.slice(0, 100).map((m, idx) => (
                            <tr key={idx} className="hover:bg-slate-855/20 transition">
                              <td className="p-3 text-emerald-400 font-bold font-mono">Bubble #{m.bubble_id}</td>
                              <td className="p-3 text-slate-300 font-mono">{m.timestamp.toFixed(2)}s</td>
                              <td className="p-3 text-slate-400 font-mono">{m.y_position} px</td>
                              <td className="p-3 text-emerald-400 font-semibold font-mono">{m.volume.toFixed(1)} mL</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </>
        )}
      </main>

      <footer className="border-t border-slate-905 bg-slate-950 py-4 px-6 text-center text-xs text-slate-500 mt-auto">
        <p>&copy; 2026 Smart Vision Flow Rate Analyzer. Developed for Gas flow calibration demonstration.</p>
      </footer>
    </div>
  );
}
