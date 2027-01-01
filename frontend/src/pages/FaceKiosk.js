import React, { useEffect, useRef, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { api } from '../services/api';
import Card from '../components/Card';
import Button from '../components/Button';
import { Camera, CheckCircle2, ShieldAlert } from 'lucide-react';
import toast from 'react-hot-toast';

export default function FaceKiosk() {
  const [selectedFacilityId, setSelectedFacilityId] = useState('');
  const [selectedSportId, setSelectedSportId] = useState('');
  const [cameraActive, setCameraActive] = useState(false);
  const [isScanning, setIsScanning] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [scanMessage, setScanMessage] = useState('Choose a complex and sport to begin.');
  const [lastEntry, setLastEntry] = useState(null);
  const [selectedManualRegistrationId, setSelectedManualRegistrationId] = useState('');
  const [manualReason, setManualReason] = useState('');
  const [manualIdentityVerified, setManualIdentityVerified] = useState(false);
  const [now, setNow] = useState(new Date());
  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const scanTimerRef = useRef(null);
  const scanBusyRef = useRef(false);

  const {
    data: facilities = [],
    isLoading: loadingFacilities,
    isError: facilitiesFailed,
    error: facilitiesError
  } = useQuery({
    queryKey: ['kiosk-facilities'],
    queryFn: () => api.get('/api/v1/facilities/')
  });

  const {
    data: eligibleMembers = [],
    isLoading: loadingEligibleMembers,
    isError: eligibleMembersFailed,
    error: eligibleMembersError
  } = useQuery({
    queryKey: ['kiosk-members', selectedFacilityId, selectedSportId],
    enabled: Boolean(selectedFacilityId && selectedSportId),
    queryFn: () => api.get(
      `/api/v1/attendance/kiosk/members?facility_id=${selectedFacilityId}&sport_id=${selectedSportId}`
    )
  });

  const manualCheckInMutation = useMutation({
    mutationFn: () => api.post('/api/v1/attendance/manager/manual-entry', {
      registration_id: selectedManualRegistrationId,
      reason: manualReason.trim(),
      identity_verified: manualIdentityVerified,
    }),
    onSuccess: (result) => {
      setLastEntry(result);
      setScanMessage(`${result.full_name || 'Member'} checked in by manager verification.`);
      setManualIdentityVerified(false);
      setManualReason('');
      stopScanning();
      toast.success('Manager-verified entry recorded.');
    },
    onError: (error) => toast.error(error.message || 'Manual entry could not be recorded')
  });

  useEffect(() => {
    if (!selectedFacilityId && facilities.length > 0) {
      setSelectedFacilityId(facilities[0].id);
    }
  }, [facilities, selectedFacilityId]);

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 15000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => () => {
    window.clearInterval(scanTimerRef.current);
    streamRef.current?.getTracks().forEach((track) => track.stop());
  }, []);

  const selectedFacility = facilities.find((facility) => facility.id === selectedFacilityId);
  const availableSports = selectedFacility?.sports || [];
  const selectedSport = availableSports.find((sport) => sport.id === selectedSportId);
  const startTime = selectedSport?.start_time?.slice(0, 5);
  const endTime = selectedSport?.end_time?.slice(0, 5);
  const currentIndiaTime = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Kolkata',
    hour: '2-digit',
    minute: '2-digit',
    hourCycle: 'h23'
  }).format(now);
  const hasSchedule = Boolean(startTime && endTime);
  const isWithinSlot = hasSchedule && currentIndiaTime >= startTime && currentIndiaTime < endTime;

  const stopScanning = () => {
    window.clearInterval(scanTimerRef.current);
    scanTimerRef.current = null;
    scanBusyRef.current = false;
    setIsScanning(false);
  };

  const stopCamera = () => {
    stopScanning();
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
    if (videoRef.current) videoRef.current.srcObject = null;
    setCameraActive(false);
  };

  const startCamera = async () => {
    setCameraError('');
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError('Camera access requires HTTPS or localhost and a supported browser.');
      return;
    }
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } }
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
      setCameraActive(true);
      setScanMessage('Camera ready. Start scanning when the entrant is in frame.');
    } catch (error) {
      stream?.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
      setCameraError(error.message || 'Camera permission was denied or no camera is available.');
    }
  };

  const scanFrame = async () => {
    if (scanBusyRef.current) return;
    const video = videoRef.current;
    if (!video || !video.videoWidth || !selectedFacilityId || !selectedSportId) return;

    scanBusyRef.current = true;
    try {
      const canvas = document.createElement('canvas');
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);
      const frame = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.85));
      if (!frame) throw new Error('Could not capture a camera frame.');

      const formData = new FormData();
      formData.append('facility_id', selectedFacilityId);
      formData.append('sport_id', selectedSportId);
      formData.append('face_photo', new File([frame], 'kiosk-frame.jpg', { type: 'image/jpeg' }));

      const result = await api.post('/api/v1/attendance/kiosk/in', formData);
      setLastEntry(result);
      setScanMessage(`${result.full_name || 'Member'} checked in successfully.`);
      stopScanning();
    } catch (error) {
      if (error.status === 404 || error.status === 400) {
        setScanMessage(error.message || 'Looking for an enrolled face...');
      } else {
        stopScanning();
        setScanMessage(error.message || 'Kiosk scan failed.');
        toast.error(error.message || 'Kiosk scan failed');
      }
    } finally {
      scanBusyRef.current = false;
    }
  };

  const startScanning = () => {
    if (!cameraActive || !isWithinSlot || !selectedSport) return;
    setLastEntry(null);
    setScanMessage('Scanning for an opted-in member. Press Stop when finished.');
    setIsScanning(true);
    scanTimerRef.current = window.setInterval(scanFrame, 1500);
    scanFrame();
  };

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 space-y-6">
      <div>
        <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight">Sports Entry Face Kiosk</h1>
        <p className="text-sm text-slate-500 mt-1">
          Manager-operated webcam prototype. Identify an opted-in member and record check-in for the selected sport.
        </p>
      </div>

      <div className="p-4 rounded-2xl border border-amber-200 bg-amber-50 text-amber-950 flex items-start gap-3">
        <ShieldAlert className="w-5 h-5 shrink-0 text-amber-700 mt-0.5" />
        <div className="text-xs leading-relaxed">
          <strong>Learning prototype, not production access control.</strong> Still-image face embeddings can be spoofed;
          this kiosk has no liveness sensor or door-controller integration. A manager must supervise entry and follow the
          facility's approved fallback procedure if a scan fails.
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 space-y-5">
          {facilitiesFailed && (
            <p role="alert" className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-800">
              Could not load sports complexes: {facilitiesError?.message || 'Please try again.'}
            </p>
          )}
          <Card className="border border-slate-200">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-5">
              <div>
                <label htmlFor="kioskFacility" className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Sports complex
                </label>
                <select
                  id="kioskFacility"
                  value={selectedFacilityId}
                  onChange={(event) => {
                    setSelectedFacilityId(event.target.value);
                    setSelectedSportId('');
                    setSelectedManualRegistrationId('');
                    setManualReason('');
                    setManualIdentityVerified(false);
                    setLastEntry(null);
                  }}
                  disabled={loadingFacilities || cameraActive}
                  className="w-full px-3 py-2.5 rounded-xl border border-slate-200 bg-white text-sm"
                >
                  <option value="">Select a complex</option>
                  {facilities.map((facility) => (
                    <option key={facility.id} value={facility.id}>{facility.name}</option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="kioskSport" className="block text-xs font-semibold text-slate-700 mb-1.5">
                  Sport / session
                </label>
                <select
                  id="kioskSport"
                  value={selectedSportId}
                  onChange={(event) => {
                    setSelectedSportId(event.target.value);
                    setSelectedManualRegistrationId('');
                    setManualReason('');
                    setManualIdentityVerified(false);
                    setLastEntry(null);
                  }}
                  disabled={!selectedFacilityId || cameraActive}
                  className="w-full px-3 py-2.5 rounded-xl border border-slate-200 bg-white text-sm"
                >
                  <option value="">Select a sport</option>
                  {availableSports.map((sport) => (
                    <option key={sport.id} value={sport.id}>
                      {sport.name}{sport.start_time && sport.end_time
                        ? ` (${sport.start_time.slice(0, 5)}-${sport.end_time.slice(0, 5)})`
                        : ' (schedule not set)'}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="aspect-video bg-slate-950 rounded-2xl overflow-hidden flex items-center justify-center">
              <video
                ref={videoRef}
                autoPlay
                playsInline
                muted
                className={`w-full h-full object-cover ${cameraActive ? '' : 'hidden'}`}
              />
              {!cameraActive && (
                <div className="text-center text-slate-400 px-6">
                  <Camera className="w-10 h-10 mx-auto mb-2" />
                  <p className="text-sm">Camera preview appears here</p>
                </div>
              )}
            </div>

            {cameraError && <p role="alert" className="mt-3 text-xs text-rose-700">{cameraError}</p>}

            <div className="mt-4 flex flex-wrap gap-3">
              {!cameraActive ? (
                <Button
                  variant="primary"
                  disabled={!selectedSportId}
                  onClick={startCamera}
                >
                  <Camera className="w-4 h-4 mr-2" /> Enable Camera
                </Button>
              ) : (
                <>
                  {!isScanning ? (
                    <Button
                      variant="primary"
                      disabled={!isWithinSlot}
                      onClick={startScanning}
                    >
                      Start Entry Scanning
                    </Button>
                  ) : (
                    <Button variant="danger" onClick={stopScanning}>Stop Scanning</Button>
                  )}
                  <Button variant="secondary" onClick={stopCamera}>Turn Camera Off</Button>
                </>
              )}
            </div>
          </Card>
        </div>

        <div className="lg:col-span-5 space-y-5">
          <Card title="Kiosk Status" className="border border-slate-200">
            <p className="text-xs text-slate-600">
              {hasSchedule
                ? `Selected slot: ${startTime}-${endTime} IST · current time ${currentIndiaTime} IST`
                : 'Select a sport with an administrator-configured daily schedule.'}
            </p>
            <div className={`mt-4 rounded-xl p-3 text-xs font-semibold ${
              isWithinSlot ? 'bg-emerald-50 text-emerald-800' : 'bg-slate-100 text-slate-600'
            }`}>
              {isWithinSlot ? 'Entry scanning is available now.' : 'Entry scanning is outside the sport schedule.'}
            </div>
            <p aria-live="polite" className="mt-4 text-sm text-slate-800">{scanMessage}</p>
          </Card>

          {lastEntry && (
            <Card className="border border-emerald-200 bg-emerald-50/60">
              <CheckCircle2 className="w-8 h-8 text-emerald-600 mb-2" />
              <h2 className="text-lg font-bold text-emerald-950">{lastEntry.full_name || 'Member checked in'}</h2>
              <p className="text-xs text-emerald-800 mt-1">
                {lastEntry.sport_name} · {lastEntry.facility_name}
              </p>
              <p className="text-xs text-emerald-800 mt-1">
                {new Date(lastEntry.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
              </p>
            </Card>
          )}

          {selectedFacilityId && selectedSportId && (
            <Card title="Manager-verified fallback" className="border border-amber-200">
              <p className="text-xs leading-relaxed text-slate-600">
                Use this only when face attendance is declined or unavailable. Check the member in person before
                recording their entry. The sport time window and approved, paid registration are still enforced.
              </p>
              {eligibleMembersFailed && (
                <p role="alert" className="mt-3 text-xs text-rose-700">
                  Could not load eligible members: {eligibleMembersError?.message || 'Please try again.'}
                </p>
              )}
              <label htmlFor="manualMember" className="block mt-3 text-xs font-semibold text-slate-700 mb-1.5">
                Eligible member
              </label>
              <select
                id="manualMember"
                value={selectedManualRegistrationId}
                onChange={(event) => setSelectedManualRegistrationId(event.target.value)}
                disabled={loadingEligibleMembers || eligibleMembers.length === 0}
                className="w-full px-3 py-2.5 rounded-xl border border-slate-200 bg-white text-sm"
              >
                <option value="">
                  {loadingEligibleMembers ? 'Loading eligible members...' : 'Select a member'}
                </option>
                {eligibleMembers.map((member) => (
                  <option key={member.registration_id} value={member.registration_id}>
                    {member.full_name || 'Member'} · {member.user_id.slice(0, 8)}
                  </option>
                ))}
              </select>
              {!loadingEligibleMembers && eligibleMembers.length === 0 && !eligibleMembersFailed && (
                <p className="mt-2 text-xs text-slate-500">No approved, paid, active members are eligible for this sport.</p>
              )}
              <label className="mt-3 flex items-start gap-2 text-xs text-slate-700">
                <input
                  type="checkbox"
                  checked={manualIdentityVerified}
                  onChange={(event) => setManualIdentityVerified(event.target.checked)}
                  className="mt-0.5 rounded text-blue-600 focus:ring-blue-500"
                />
                <span>I verified this member in person before recording entry.</span>
              </label>
              <label className="mt-3 block text-xs font-semibold text-slate-700">
                Reason for manual entry
                <textarea
                  value={manualReason}
                  onChange={(event) => setManualReason(event.target.value)}
                  required
                  rows={2}
                  className="mt-1 w-full rounded-xl border border-slate-200 px-3 py-2 text-sm"
                  placeholder="For example, camera could not identify the member"
                />
              </label>
              <Button
                variant="secondary"
                className="w-full mt-3"
                disabled={
                  !selectedManualRegistrationId ||
                  !manualIdentityVerified ||
                  !manualReason.trim() ||
                  !isWithinSlot ||
                  manualCheckInMutation.isPending
                }
                loading={manualCheckInMutation.isPending}
                onClick={() => manualCheckInMutation.mutate()}
              >
                Verify and Record Entry
              </Button>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
