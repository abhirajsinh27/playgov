import React, { useState, useEffect, useRef } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useSearchParams, useNavigate, Link } from 'react-router-dom';
import { useAuthStore } from '../store/useAuthStore';
import { api } from '../services/api';
import Card from '../components/Card';
import Button from '../components/Button';
import DropzoneImage from '../components/DropzoneImage';
import {
  Building2,
  Trophy,
  FileCheck,
  Clock,
  CheckCircle,
  XCircle,
  AlertCircle,
  CalendarCheck,
  ArrowRight,
  ShieldAlert,
  Download,
  Search,
  Camera,
  RefreshCw
} from 'lucide-react';
import toast from 'react-hot-toast';

let razorpayScriptPromise;

function loadRazorpayCheckout() {
  if (window.Razorpay) return Promise.resolve();
  if (!razorpayScriptPromise) {
    razorpayScriptPromise = new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = 'https://checkout.razorpay.com/v1/checkout.js';
      script.async = true;
      script.onload = () => resolve();
      script.onerror = () => {
        razorpayScriptPromise = null;
        reject(new Error('Could not load Razorpay Checkout. Check your internet connection and try again.'));
      };
      document.body.appendChild(script);
    });
  }
  return razorpayScriptPromise;
}

const formatPrice = (value) => {
  if (value === null || value === undefined || value === '') return 'Pricing not set';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0
  }).format(Number(value));
};

const parseApiDate = (value) => new Date(
  typeof value === 'string' && !/[zZ]|[+-]\d{2}:\d{2}$/.test(value)
    ? `${value}Z`
    : value
);

const indiaMonthFor = (value) => {
  const parts = new Intl.DateTimeFormat('en', {
    timeZone: 'Asia/Kolkata',
    year: 'numeric',
    month: '2-digit'
  }).formatToParts(parseApiDate(value));
  const year = parts.find((part) => part.type === 'year')?.value;
  const month = parts.find((part) => part.type === 'month')?.value;
  return `${year}-${month}`;
};

const isMembershipActive = (registration) =>
  registration.status === 'approved' &&
  registration.payment_status === 'paid' &&
  registration.membership_expires_at &&
  parseApiDate(registration.membership_expires_at).getTime() > Date.now();

export default function RegisterSport() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user, accessToken, setAuth } = useAuthStore();
  const isProfileIncomplete =
    !user?.full_name ||
    !user?.phone ||
    !user?.date_of_birth ||
    !user?.address ||
    !user?.emergency_contact_name ||
    !user?.emergency_contact_phone;
  const [profileForm, setProfileForm] = useState({
    full_name: user?.full_name || '',
    phone: user?.phone || '',
    date_of_birth: user?.date_of_birth || '',
    address: user?.address || '',
    emergency_contact_name: user?.emergency_contact_name || '',
    emergency_contact_phone: user?.emergency_contact_phone || '',
  });
  const saveProfileMutation = useMutation({
    mutationFn: (payload) => api.patch('/api/v1/auth/me', payload),
    onSuccess: (updatedUser) => {
      setAuth(accessToken, updatedUser, false);
      toast.success('Profile saved! You can now submit your application.');
    },
    onError: (err) => toast.error(err.message || 'Could not save profile.'),
  });

  const [selectedFacilityId, setSelectedFacilityId] = useState(
    searchParams.get('facilityId') || ''
  );
  const [selectedSportId, setSelectedSportId] = useState(
    searchParams.get('sportId') || ''
  );
  const [doctorLetterFile, setDoctorLetterFile] = useState(null);
  const [facePhotoFile, setFacePhotoFile] = useState(null);
  const [facePreviewUrl, setFacePreviewUrl] = useState('');
  const [attendanceMethod, setAttendanceMethod] = useState('');
  const [faceCameraActive, setFaceCameraActive] = useState(false);
  const [faceCameraError, setFaceCameraError] = useState('');
  const [faceConsentChecked, setFaceConsentChecked] = useState(false);
  const [fileError, setFileError] = useState('');
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [emergencyPhone, setEmergencyPhone] = useState('');
  const [hasMedicalCleared, setHasMedicalCleared] = useState(false);
  const [formError, setFormError] = useState('');
  const [registrationSearch, setRegistrationSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const faceVideoRef = useRef(null);
  const faceStreamRef = useRef(null);

  // 1. Fetch all facilities & their sports
  const { data: facilities = [], isLoading: loadingFacilities } = useQuery({
    queryKey: ['facilities'],
    queryFn: () => api.get('/api/v1/facilities/'),
  });

  // 2. Fetch citizen's existing registrations
  const { data: myRegistrations = [], isLoading: loadingRegs } = useQuery({
    queryKey: ['my-registrations'],
    queryFn: () => api.get('/api/v1/registrations/my'),
  });

  const {
    data: paymentMode,
    isLoading: loadingPaymentMode,
    isError: paymentModeFailed,
    error: paymentModeError
  } = useQuery({
    queryKey: ['payment-mode'],
    queryFn: () => api.get('/api/v1/registrations/payment/mode')
  });

  // Selected facility object and its sports
  const currentFacility = facilities.find((f) => f.id === selectedFacilityId);
  const availableSports = currentFacility?.sports || [];
  const selectedSport = availableSports.find((sport) => sport.id === selectedSportId);
  const currentIndiaMonth = indiaMonthFor(Date.now());
  const selectedSportRegistrations = myRegistrations.filter(
    (registration) =>
      registration.facility_id === selectedFacilityId &&
      registration.sport_id === selectedSportId
  );
  const registeredThisMonth = selectedSportRegistrations.some((registration) =>
    registration.registration_month
      ? registration.registration_month.slice(0, 7) === currentIndiaMonth
      : indiaMonthFor(registration.created_at) === currentIndiaMonth
  );
  const hasActiveMembership = selectedSportRegistrations.some(isMembershipActive);
  const suspendedRegistration = selectedSportRegistrations.find((reg) => reg.status === 'suspended');
  const registrationBlocked = registeredThisMonth || hasActiveMembership || Boolean(suspendedRegistration);
  const filteredRegistrations = myRegistrations.filter((reg) => {
    const matchesStatus = statusFilter === 'all' || reg.status === statusFilter;
    const searchText = registrationSearch.trim().toLowerCase();
    const matchesSearch = !searchText || [
      reg.sport?.name,
      reg.facility?.name,
      reg.status,
      reg.payment_status
    ].some((value) => value?.toLowerCase().includes(searchText));
    return matchesStatus && matchesSearch;
  });

  // Update selected sport if facility changes
  useEffect(() => {
    if (searchParams.get('facilityId')) {
      setSelectedFacilityId(searchParams.get('facilityId'));
    }
    if (searchParams.get('sportId')) {
      setSelectedSportId(searchParams.get('sportId'));
    }
  }, [searchParams]);

  useEffect(() => () => {
    faceStreamRef.current?.getTracks().forEach((track) => track.stop());
  }, []);

  const stopFaceCamera = () => {
    faceStreamRef.current?.getTracks().forEach((track) => track.stop());
    faceStreamRef.current = null;
    if (faceVideoRef.current) faceVideoRef.current.srcObject = null;
    setFaceCameraActive(false);
  };

  const startFaceCamera = async () => {
    setFaceCameraError('');
    if (!navigator.mediaDevices?.getUserMedia) {
      setFaceCameraError('Camera access requires HTTPS or localhost and a supported browser.');
      return;
    }

    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: false,
        video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } }
      });
      faceStreamRef.current = stream;
      if (faceVideoRef.current) {
        faceVideoRef.current.srcObject = stream;
        await faceVideoRef.current.play();
      }
      setFaceCameraActive(true);
    } catch (error) {
      stream?.getTracks().forEach((track) => track.stop());
      faceStreamRef.current = null;
      setFaceCameraError(error.message || 'Camera permission was denied or no camera is available.');
    }
  };

  const captureFace = async () => {
    const video = faceVideoRef.current;
    if (!video?.videoWidth || !video.videoHeight) {
      setFaceCameraError('Wait for the camera preview before capturing your face.');
      return;
    }

    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const context = canvas.getContext('2d');
    if (!context) {
      setFaceCameraError('Could not prepare the camera image. Please try again.');
      return;
    }
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    const imageBlob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.9));
    if (!imageBlob) {
      setFaceCameraError('Could not capture the camera image. Please try again.');
      return;
    }

    setFacePhotoFile(new File([imageBlob], 'face-enrollment.jpg', { type: 'image/jpeg' }));
    setFacePreviewUrl(canvas.toDataURL('image/jpeg', 0.8));
    setFaceCameraError('');
    stopFaceCamera();
  };

  // Create Registration Mutation
  const registerMutation = useMutation({
    mutationFn: async () => {
      const formData = new FormData();
      formData.append('facility_id', selectedFacilityId);
      formData.append('sport_id', selectedSportId);
      formData.append('doctor_letter', doctorLetterFile);
      formData.append('face_consent', attendanceMethod === 'face' && faceConsentChecked ? 'true' : 'false');
      if (attendanceMethod === 'face' && facePhotoFile) {
        formData.append('face_photo', facePhotoFile);
      }

      return api.post('/api/v1/registrations/', formData);
    },
    onSuccess: () => {
      toast.success('Registration submitted! Status is pending admin review.');
      queryClient.invalidateQueries(['my-registrations']);
      setDoctorLetterFile(null);
      setFacePhotoFile(null);
      setFacePreviewUrl('');
      setAttendanceMethod('');
      setFaceConsentChecked(false);
      stopFaceCamera();
      setHasMedicalCleared(false);
    },
    onError: (err) => {
      setFormError(err.message || 'Failed to submit registration');
      toast.error(err.message || 'Submission failed');
    },
  });

  const paymentMutation = useMutation({
    mutationFn: async (registration) => {
      if (paymentMode?.mode === 'demo') {
        return api.post(
          `/api/v1/registrations/${registration.id}/payment/demo`,
          {}
        );
      }
      if (paymentMode?.mode !== 'test' && paymentMode?.mode !== 'live') {
        throw new Error('Payment mode is unavailable. Refresh and try again.');
      }

      const order = await api.post(
        `/api/v1/registrations/${registration.id}/payment/order`,
        {}
      );
      await loadRazorpayCheckout();

      return new Promise((resolve, reject) => {
        let settled = false;
        let checkoutResponseReceived = false;
        const finish = (callback, value) => {
          if (settled) return;
          settled = true;
          callback(value);
        };
        const checkout = new window.Razorpay({
          key: order.key_id,
          amount: order.amount,
          currency: order.currency,
          order_id: order.order_id,
          name: 'PlayGov',
          description: order.description,
          prefill: {
            name: user?.full_name || '',
            email: user?.email || ''
          },
          notes: { registration_id: registration.id },
          theme: { color: '#2563eb' },
          handler: async (response) => {
            checkoutResponseReceived = true;
            try {
              const verified = await api.post(
                `/api/v1/registrations/${registration.id}/payment/verify`,
                response
              );
              finish(resolve, verified);
            } catch (error) {
              finish(reject, error);
            }
          },
          modal: {
            ondismiss: () => {
              if (!checkoutResponseReceived) finish(reject, new Error('Payment was cancelled.'));
            }
          }
        });
        checkout.on('payment.failed', (event) => {
          const description = event?.error?.description || 'Razorpay payment failed.';
          finish(reject, new Error(description));
        });
        checkout.open();
      });
    },
    onSuccess: () => {
      toast.success(
        paymentMode?.mode === 'demo'
          ? 'Demo payment recorded. No money was charged.'
          : 'Payment verified. The sport is now active.'
      );
      queryClient.invalidateQueries(['my-registrations']);
      queryClient.invalidateQueries(['admin-reports']);
    },
    onError: (err) => {
      queryClient.invalidateQueries(['my-registrations']);
      toast.error(err.message || 'Payment could not be completed');
    }
  });

  const handleSubmit = (e) => {
    e.preventDefault();
    setFormError('');
    setFileError('');

    if (!selectedFacilityId) {
      setFormError('Please select a sports complex.');
      return;
    }
    if (!selectedSportId) {
      setFormError('Please select a sport.');
      return;
    }
    if (!doctorLetterFile) {
      setFileError('Please upload the doctor fitness clearance certificate.');
      return;
    }
    if (!hasMedicalCleared) {
      setFormError('You must confirm the health and fitness declaration.');
      return;
    }
    if (!attendanceMethod) {
      setFormError('Choose face kiosk or manager-verified attendance.');
      return;
    }
    if (attendanceMethod === 'face' && !facePhotoFile) {
      setFormError('Capture your face with the webcam to use face kiosk attendance.');
      return;
    }
    if (attendanceMethod === 'face' && !faceConsentChecked) {
      setFormError('Confirm your consent before enrolling a face reference.');
      return;
    }

    registerMutation.mutate();
  };

  const getStatusBadge = (status) => {
    switch (status) {
      case 'approved':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
            <CheckCircle className="w-3.5 h-3.5" /> Approved
          </span>
        );
      case 'rejected':
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200">
            <XCircle className="w-3.5 h-3.5" /> Rejected
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200">
            <Clock className="w-3.5 h-3.5" /> Pending Review
          </span>
        );
    }
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-10">
      <div>
        <h1 className="text-3xl font-extrabold text-slate-900 tracking-tight">
          Sport Enrollment & Medical Clearance
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Apply to join an Ahmedabad municipal sports complex with doctor-approved fitness clearance.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">
        {/* Left: Registration Form */}
        <div className="lg:col-span-7">
          <Card
            title="Registration Application Form"
            subtitle="Fill details and attach your doctor's certificate"
            className="border border-slate-200"
          >
            {formError && (
              <div className="mb-5 p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 shrink-0" />
                <span>{formError}</span>
              </div>
            )}

            {isProfileIncomplete ? (
              <div className="space-y-4">
                <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs">
                  Please complete your citizen profile (phone, date of birth, address, and emergency contact) before submitting your first application.
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Full Name</label>
                    <input
                      type="text"
                      value={profileForm.full_name}
                      onChange={(e) => setProfileForm({ ...profileForm, full_name: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Phone (10-digit Indian mobile)</label>
                    <input
                      type="tel"
                      placeholder="9876543210"
                      value={profileForm.phone}
                      onChange={(e) => setProfileForm({ ...profileForm, phone: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Date of Birth</label>
                    <input
                      type="date"
                      value={profileForm.date_of_birth}
                      onChange={(e) => setProfileForm({ ...profileForm, date_of_birth: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Emergency Contact Name</label>
                    <input
                      type="text"
                      value={profileForm.emergency_contact_name}
                      onChange={(e) => setProfileForm({ ...profileForm, emergency_contact_name: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Emergency Contact Phone</label>
                    <input
                      type="tel"
                      placeholder="9876543210"
                      value={profileForm.emergency_contact_phone}
                      onChange={(e) => setProfileForm({ ...profileForm, emergency_contact_phone: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-semibold text-slate-700 mb-1">Address</label>
                    <input
                      type="text"
                      value={profileForm.address}
                      onChange={(e) => setProfileForm({ ...profileForm, address: e.target.value })}
                      className="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm"
                    />
                  </div>
                </div>
                <Button
                  type="button"
                  variant="primary"
                  loading={saveProfileMutation.isPending}
                  onClick={() => saveProfileMutation.mutate(profileForm)}
                >
                  Save Profile & Continue
                </Button>
              </div>
            ) : (
            <form onSubmit={handleSubmit} className="space-y-5">
              {/* Complex Selection */}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  1. Select Sports Complex <span className="text-rose-500">*</span>
                </label>
                <div className="relative">
                  <select
                    value={selectedFacilityId}
                    onChange={(e) => {
                      setSelectedFacilityId(e.target.value);
                      setSelectedSportId('');
                    }}
                    className="w-full px-3.5 py-2.5 bg-slate-50/50 border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                  >
                    <option value="">-- Choose Government Sports Arena --</option>
                    {facilities.map((fac) => (
                      <option key={fac.id} value={fac.id}>
                        {fac.name} ({fac.sports?.length || 0} sports)
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {/* Sport Selection */}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  2. Select Desired Sport Discipline <span className="text-rose-500">*</span>
                </label>
                <select
                  value={selectedSportId}
                  disabled={!selectedFacilityId}
                  onChange={(e) => setSelectedSportId(e.target.value)}
                  className="w-full px-3.5 py-2.5 bg-slate-50/50 border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500 disabled:opacity-50 disabled:bg-slate-100"
                >
                  <option value="">
                    {selectedFacilityId
                      ? '-- Select Sport at this Center --'
                      : '-- Select Complex First --'}
                  </option>
                  {availableSports.map((sport) => (
                    <option key={sport.id} value={sport.id}>
                      {sport.name}
                    </option>
                  ))}
                </select>
                {currentFacility && (
                  <p className="text-[11px] text-slate-500 mt-1">
                    Arena address: {currentFacility.address}
                  </p>
                )}
                {selectedSport && (
                  <div className="mt-3 rounded-xl border border-blue-200 bg-blue-50 px-3 py-2 flex items-center justify-between gap-3">
                    <div>
                      <p className="text-[10px] uppercase font-bold text-blue-600">Monthly Membership Fee</p>
                      <p className="text-sm font-bold text-blue-800">{formatPrice(selectedSport.monthly_price)} / month</p>
                    </div>
                    {selectedSport.capacity !== null && selectedSport.capacity !== undefined && (
                      <span
                        className={`px-2.5 py-1 rounded-lg text-xs font-bold border ${
                          selectedSport.seats_left === 0
                            ? 'bg-rose-50 text-rose-700 border-rose-200'
                            : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                        }`}
                      >
                        {selectedSport.seats_left === 0 ? 'Full' : `${selectedSport.seats_left} seats left`}
                      </span>
                    )}
                  </div>
                )}
                {selectedSport && registrationBlocked && (
                  <p className={`mt-3 rounded-xl border px-3 py-2 text-xs ${
                    suspendedRegistration
                      ? 'border-rose-200 bg-rose-50 text-rose-900'
                      : 'border-amber-200 bg-amber-50 text-amber-900'
                  }`}>
                    {suspendedRegistration
                      ? `Your membership for this sport is suspended${suspendedRegistration.suspension_reason ? ` (${suspendedRegistration.suspension_reason})` : ''}. Contact your complex manager to reinstate it.`
                      : hasActiveMembership
                        ? 'Your paid membership is active until it expires. You can renew after that date.'
                        : 'You have already submitted an application for this sport at this complex this month.'}
                  </p>
                )}
              </div>

              {/* Personal Details */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                    Full Name (as per ID)
                  </label>
                  <input
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="w-full px-3.5 py-2.5 bg-slate-50/50 border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                    Emergency Contact Number
                  </label>
                  <input
                    type="tel"
                    value={emergencyPhone}
                    onChange={(e) => setEmergencyPhone(e.target.value)}
                    placeholder="+91 98765 43210"
                    className="w-full px-3.5 py-2.5 bg-slate-50/50 border border-slate-200 rounded-xl text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                  />
                </div>
              </div>

              {/* Blank certificate template supplied by the municipal authority */}
              <div className="p-4 rounded-2xl border border-blue-200 bg-blue-50/70 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                <div>
                  <p className="text-sm font-bold text-blue-950">Medical Fitness Certificate</p>
                  <p className="text-xs text-blue-800 mt-1 leading-relaxed">
                    Download this blank form, print it, and have a registered medical practitioner fill it and stamp it.
                    Upload the completed and signed certificate below.
                  </p>
                </div>
                <a
                  href="/certificateformat.pdf"
                  download="certificateformat.pdf"
                  type="application/pdf"
                  className="inline-flex items-center justify-center gap-2 shrink-0 px-4 py-2.5 rounded-xl bg-blue-600 text-white text-xs font-bold hover:bg-blue-700 transition"
                >
                  <Download className="w-4 h-4" />
                  Download Blank Form
                </a>
              </div>

              {/* Doctor's Fitness Clearance Letter Dropzone */}
              <div className="pt-2">
                <DropzoneImage
                  file={doctorLetterFile}
                  onFileSelect={(f) => {
                    setDoctorLetterFile(f);
                    setFileError('');
                  }}
                  onFileRemove={() => setDoctorLetterFile(null)}
                  error={fileError}
                  maxSizeMB={2}
                />
              </div>

              <fieldset className="p-4 rounded-2xl border border-indigo-200 bg-indigo-50/60 space-y-3">
                <legend className="px-1 text-xs font-bold text-indigo-950">
                  Choose attendance verification <span className="text-rose-600">*</span>
                </legend>
                <label className="flex items-start gap-2.5 cursor-pointer">
                  <input
                    type="radio"
                    name="attendanceMethod"
                    value="face"
                    checked={attendanceMethod === 'face'}
                    onChange={() => {
                      setAttendanceMethod('face');
                      setFaceConsentChecked(false);
                      setFacePhotoFile(null);
                      setFacePreviewUrl('');
                      setFaceCameraError('');
                    }}
                    className="mt-0.5 text-indigo-600 focus:ring-indigo-500"
                  />
                  <span className="text-xs text-indigo-950 leading-relaxed">
                    <strong>Face kiosk attendance.</strong> Webcam capture is required for this option.
                  </span>
                </label>
                <label className="flex items-start gap-2.5 cursor-pointer">
                  <input
                    type="radio"
                    name="attendanceMethod"
                    value="manager"
                    checked={attendanceMethod === 'manager'}
                    onChange={() => {
                      setAttendanceMethod('manager');
                      setFaceConsentChecked(false);
                      setFacePhotoFile(null);
                      setFacePreviewUrl('');
                      setFaceCameraError('');
                      stopFaceCamera();
                    }}
                    className="mt-0.5 text-indigo-600 focus:ring-indigo-500"
                  />
                  <span className="text-xs text-indigo-950 leading-relaxed">
                    <strong>Manager-verified entry instead.</strong> No face reference will be enrolled for this request.
                    A complex manager must verify the member in person and record entry manually.
                  </span>
                </label>
                <p className="text-[11px] text-indigo-800 leading-relaxed">
                  The webcam image is converted to an encrypted face reference; the original capture is not kept as a
                  photo. Face matching can be fooled and is not proof of identity. You can withdraw face consent later.
                  {' '}Read the <Link to="/privacy" className="font-semibold underline">privacy notice</Link>.
                </p>

                {attendanceMethod === 'face' && (
                  <div className="space-y-3 border-t border-indigo-200 pt-3">
                    <label className="flex items-start gap-2 text-xs text-indigo-950">
                      <input
                        type="checkbox"
                        checked={faceConsentChecked}
                        onChange={(event) => setFaceConsentChecked(event.target.checked)}
                        className="mt-0.5 rounded text-indigo-600 focus:ring-indigo-500"
                      />
                      <span>
                        I explicitly consent to storing an encrypted face reference for manager-supervised attendance.
                        I understand I can withdraw this consent later.
                      </span>
                    </label>
                    <div className="aspect-video max-w-lg bg-slate-950 rounded-xl overflow-hidden flex items-center justify-center">
                      {facePreviewUrl ? (
                        <img src={facePreviewUrl} alt="Captured face preview" className="w-full h-full object-cover" />
                      ) : (
                        <video
                          ref={faceVideoRef}
                          autoPlay
                          playsInline
                          muted
                          className={`w-full h-full object-cover ${faceCameraActive ? '' : 'hidden'}`}
                        />
                      )}
                      {!faceCameraActive && !facePreviewUrl && (
                        <div className="text-center text-slate-400 px-5">
                          <Camera className="w-8 h-8 mx-auto mb-2" />
                          <p className="text-xs">Enable your camera to capture a clear face image.</p>
                        </div>
                      )}
                    </div>
                    {faceCameraError && (
                      <p role="alert" className="text-xs text-rose-700">{faceCameraError}</p>
                    )}
                    {facePhotoFile && (
                      <p className="text-xs font-semibold text-emerald-700">
                        Face capture ready. The image will be processed when you submit the application.
                      </p>
                    )}
                    <div className="flex flex-wrap gap-2">
                      {!faceCameraActive && !facePhotoFile && (
                        <Button type="button" variant="secondary" onClick={startFaceCamera}>
                          <Camera className="w-4 h-4" /> Enable Camera
                        </Button>
                      )}
                      {faceCameraActive && (
                        <>
                          <Button type="button" variant="primary" onClick={captureFace}>
                            Capture Face
                          </Button>
                          <Button type="button" variant="secondary" onClick={stopFaceCamera}>
                            Stop Camera
                          </Button>
                        </>
                      )}
                      {facePhotoFile && (
                        <Button
                          type="button"
                          variant="secondary"
                          onClick={() => {
                            setFacePhotoFile(null);
                            setFacePreviewUrl('');
                            startFaceCamera();
                          }}
                        >
                          <RefreshCw className="w-4 h-4" /> Retake
                        </Button>
                      )}
                    </div>
                  </div>
                )}
              </fieldset>

              {/* Confirmation check */}
              <div className="p-3.5 rounded-xl bg-blue-50/60 border border-blue-100 flex items-start gap-2.5">
                <input
                  type="checkbox"
                  id="medicalDeclaration"
                  checked={hasMedicalCleared}
                  onChange={(e) => setHasMedicalCleared(e.target.checked)}
                  className="mt-0.5 rounded text-blue-600 focus:ring-blue-500 h-4 w-4"
                />
                <label htmlFor="medicalDeclaration" className="text-xs text-blue-900 leading-relaxed cursor-pointer">
                  I solemnly declare that the attached doctor's certificate is genuine and issued by a registered medical practitioner, confirming I am physically fit to participate in sports.
                </label>
              </div>

              <Button
                type="submit"
                variant="primary"
                loading={registerMutation.isPending}
                disabled={registerMutation.isPending || loadingRegs || registrationBlocked}
                className="w-full py-3"
              >
                {hasActiveMembership
                  ? 'Membership currently active'
                  : registeredThisMonth
                    ? 'Monthly registration already submitted'
                    : 'Submit Registration for Verification'}
              </Button>
            </form>
            )}
          </Card>
        </div>

        {/* Right: Existing Registrations */}
        <div className="lg:col-span-5 space-y-6">
          <Card
            title="My Enrolled Sports"
            subtitle="Monthly enrollment status and membership dates"
            className="border border-slate-200"
          >
            {loadingRegs && (
              <div className="py-12 text-center text-xs text-slate-400">
                Checking your registrations...
              </div>
            )}

            {!loadingRegs && myRegistrations.length === 0 && (
              <div className="py-12 text-center">
                <FileCheck className="w-10 h-10 text-slate-300 mx-auto mb-2" />
                <p className="text-sm font-semibold text-slate-700">No registrations yet</p>
                <p className="text-xs text-slate-400 mt-1">
                  Fill out the form on the left to apply for a sport.
                </p>
              </div>
            )}

            {myRegistrations.length > 0 && (
              <div className="mb-4 space-y-3">
                <label className="relative block">
                  <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
                  <input
                    type="search"
                    value={registrationSearch}
                    onChange={(e) => setRegistrationSearch(e.target.value)}
                    placeholder="Search sport or complex"
                    aria-label="Search enrolled sports"
                    className="w-full pl-9 pr-3 py-2.5 rounded-xl border border-slate-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-blue-500/20 focus:border-blue-500"
                  />
                </label>
                <div className="flex flex-wrap gap-2" role="group" aria-label="Filter registrations by status">
                  {[
                    ['all', 'All'],
                    ['pending', 'Pending'],
                    ['approved', 'Approved'],
                    ['rejected', 'Rejected']
                  ].map(([value, label]) => {
                    const count = value === 'all'
                      ? myRegistrations.length
                      : myRegistrations.filter((reg) => reg.status === value).length;
                    return (
                      <button
                        key={value}
                        type="button"
                        onClick={() => setStatusFilter(value)}
                        aria-pressed={statusFilter === value}
                        className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                          statusFilter === value
                            ? 'border-blue-600 bg-blue-600 text-white'
                            : 'border-slate-200 bg-white text-slate-600 hover:border-blue-300 hover:text-blue-700'
                        }`}
                      >
                        {label} <span className={statusFilter === value ? 'text-blue-100' : 'text-slate-400'}>{count}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            <div className="space-y-3.5">
              {filteredRegistrations.map((reg) => (
                <div
                  key={reg.id}
                  className="p-4 rounded-xl border border-slate-200/90 bg-slate-50/50 hover:bg-white transition flex flex-col justify-between gap-3"
                >
                  <div className="flex items-start justify-between">
                    <div>
                      <h4 className="font-bold text-slate-900 text-sm">
                        {reg.sport?.name || 'Sport'}
                      </h4>
                      <p className="text-xs text-slate-500 mt-0.5">
                        {reg.facility?.name || 'Complex'}
                      </p>
                      {reg.sport?.start_time && reg.sport?.end_time && (
                        <p className="text-[11px] text-slate-500 mt-1">
                          Daily session: {reg.sport.start_time.slice(0, 5)}-{reg.sport.end_time.slice(0, 5)} IST
                        </p>
                      )}
                    </div>
                    {getStatusBadge(reg.status)}
                  </div>

                  <div className="rounded-lg bg-blue-50 border border-blue-100 px-2.5 py-2">
                    <p className="text-[10px] text-blue-600 font-semibold">Monthly Membership Fee</p>
                    <p className="text-xs font-bold text-blue-800">{formatPrice(reg.sport?.monthly_price)} / month</p>
                  </div>

                  {reg.status === 'approved' && (
                    reg.payment_status === 'paid' ? (
                      <div className={`w-full rounded-xl border px-3 py-2.5 text-center text-xs font-bold ${
                        isMembershipActive(reg)
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                          : 'border-slate-200 bg-slate-100 text-slate-600'
                      }`}>
                        {isMembershipActive(reg)
                            ? `Membership active until ${parseApiDate(reg.membership_expires_at).toLocaleDateString()}`
                            : `Membership ended${reg.membership_expires_at ? ` on ${parseApiDate(reg.membership_expires_at).toLocaleDateString()}` : ''}`}
                      </div>
                    ) : (
                      <>
                        {paymentMode?.mode === 'test' && (
                          <div
                            role="status"
                            className="w-full rounded-xl border border-amber-300 bg-amber-50 px-3 py-2 text-center text-xs font-bold text-amber-900"
                          >
                            TEST MODE: no real money is charged.
                          </div>
                        )}
                        <button
                          type="button"
                          className="w-full inline-flex items-center justify-center rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-bold text-white shadow-sm hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
                          onClick={() => paymentMutation.mutate(reg)}
                          disabled={
                            paymentMutation.isPending ||
                            loadingPaymentMode ||
                            paymentModeFailed ||
                            paymentMode?.mode === 'unconfigured'
                          }
                        >
                          {loadingPaymentMode
                            ? 'Checking payment option...'
                            : paymentMode?.mode === 'demo'
                              ? 'Simulate demo payment'
                              : paymentMode?.mode === 'test'
                                ? 'Pay with Razorpay (Test Mode)'
                                : paymentMode?.mode === 'unconfigured'
                                  ? 'Payment unavailable'
                                  : 'Pay with Razorpay'}
                        </button>
                        {paymentMode?.mode === 'demo' && (
                          <p className="text-[11px] text-amber-700 text-center">
                            Demo only: no money is charged; this marks the registration paid for testing.
                          </p>
                        )}
                        {paymentModeFailed && (
                          <p role="alert" className="text-[11px] text-rose-700">
                            Could not load payment options: {paymentModeError?.message || 'Refresh and try again.'}
                          </p>
                        )}
                        {paymentMode?.mode === 'unconfigured' && (
                          <p role="alert" className="text-[11px] text-rose-700">
                            Payment is unavailable. Configure Razorpay credentials or local development demo mode.
                          </p>
                        )}
                      </>
                    )
                  )}

                  <div className="text-[11px] text-slate-400 flex items-center justify-between border-t border-slate-200/60 pt-2">
                    <span>Applied: {parseApiDate(reg.created_at).toLocaleDateString()}</span>
                    {reg.status === 'approved' && (
                      <Link
                        to="/attendance"
                        className="text-blue-600 font-semibold hover:underline flex items-center gap-1"
                      >
                        Check-in Now <ArrowRight className="w-3 h-3" />
                      </Link>
                    )}
                    {reg.status === 'pending' && (
                      <span className="text-amber-600 font-medium">Under admin review</span>
                    )}
                  </div>
                </div>
              ))}
              {myRegistrations.length > 0 && filteredRegistrations.length === 0 && (
                <div className="py-8 text-center rounded-xl border border-dashed border-slate-200">
                  <p className="text-sm font-semibold text-slate-700">No matching registrations</p>
                  <p className="text-xs text-slate-400 mt-1">Try another search or status filter.</p>
                </div>
              )}
            </div>
          </Card>

          {/* Guidelines box */}
          <div className="p-4 rounded-2xl bg-amber-50/80 border border-amber-200 text-amber-900 text-xs space-y-2">
            <h4 className="font-bold flex items-center gap-1.5">
              <ShieldAlert className="w-4 h-4 text-amber-600" /> Medical Clearance Requirements
            </h4>
            <ul className="list-disc pl-4 space-y-1 text-amber-800">
              <li>Doctor's letter must state candidate is free from communicable or acute cardiac issues.</li>
              <li>Must be stamped and signed with Doctor's MCI/GMC registration number.</li>
              <li>Approvals are usually completed by sports officer within 24 business hours.</li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
