import { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '../../services/api';
import Card from '../../components/Card';
import Button from '../../components/Button';
import Modal from '../../components/Modal';
import { useAuthStore } from '../../store/useAuthStore';
import { PageTitle } from '../common';
import { Plus, Pencil, Trash2 } from 'lucide-react';
import toast from 'react-hot-toast';

const formatPrice = (value) => {
  if (value === null || value === undefined || value === '') return 'Not set';
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0
  }).format(Number(value));
};

const weekdayLabels = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

export default function ComplexesPage() {
const activeTab = 'facilities';

const queryClient = useQueryClient();

const { user, role } = useAuthStore();

const isSuperAdmin = role === 'super_admin';

const [facilityModalOpen, setFacilityModalOpen] = useState(false);

const [newFacility, setNewFacility] = useState({ name: '', address: '', contact_number: '', capacity: '', description: '' });

const [facilityBeingEdited, setFacilityBeingEdited] = useState(null);

const [facilityEditForm, setFacilityEditForm] = useState({ name: '', address: '', contact_number: '', capacity: '', description: '' });

const [sportModalOpen, setSportModalOpen] = useState(false);

const [selectedFacForSport, setSelectedFacForSport] = useState('');

const [newSport, setNewSport] = useState({
    name: '',
    description: '',
    monthly_price: '',
    start_time: '',
    end_time: '',
    operating_days: [0, 1, 2, 3, 4, 5],
    capacity: ''
  });

const [scheduleSport, setScheduleSport] = useState(null);

const [sportSchedule, setSportSchedule] = useState({ start_time: '', end_time: '' });

const [sportBeingEdited, setSportBeingEdited] = useState(null);

const [sportEditForm, setSportEditForm] = useState({
    name: '',
    description: '',
    monthly_price: '',
    operating_days: [0, 1, 2, 3, 4, 5],
    capacity: ''
  });

const { data: facilities = [], isLoading: loadingFacilities } = useQuery({
    queryKey: ['admin-facilities', role, user?.facility_id],
    queryFn: () => api.get('/api/v1/facilities/'),
  });

const deleteFacilityMutation = useMutation({
    mutationFn: (facilityId) => api.delete(`/api/v1/facilities/${facilityId}`),
    onSuccess: () => {
      toast.success('Complex and its sports, registrations, and attendance were removed.');
      queryClient.invalidateQueries({ queryKey: ['admin-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['public-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['kiosk-facilities'] });
      queryClient.invalidateQueries(['admin-all-registrations']);
      queryClient.invalidateQueries(['admin-reports']);
    },
    onError: (err) => toast.error(err.message || 'Failed to remove complex'),
  });

const deleteSportMutation = useMutation({
    mutationFn: ({ facilityId, sportId }) =>
      api.delete(`/api/v1/facilities/${facilityId}/sports/${sportId}`),
    onSuccess: () => {
      toast.success('Sport and its registrations and attendance were removed.');
      queryClient.invalidateQueries({ queryKey: ['admin-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['public-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['kiosk-facilities'] });
      queryClient.invalidateQueries(['admin-all-registrations']);
      queryClient.invalidateQueries(['admin-reports']);
    },
    onError: (err) => toast.error(err.message || 'Failed to remove sport'),
  });

const createFacilityMutation = useMutation({
    mutationFn: (data) => api.post('/api/v1/facilities/', data),
    onSuccess: () => {
      toast.success('Facility added successfully!');
      queryClient.invalidateQueries({ queryKey: ['admin-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['public-facilities'] });
      queryClient.invalidateQueries(['admin-reports']);
      setFacilityModalOpen(false);
      setNewFacility({ name: '', address: '', contact_number: '', capacity: '', description: '' });
    },
    onError: (err) => toast.error(err.message || 'Failed to add facility'),
  });

const updateFacilityMutation = useMutation({
    mutationFn: ({ facilityId, data }) => api.patch(`/api/v1/facilities/${facilityId}`, data),
    onSuccess: () => {
      toast.success('Sports complex details updated.');
      queryClient.invalidateQueries({ queryKey: ['admin-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['public-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['admin-reports'] });
      setFacilityBeingEdited(null);
    },
    onError: (err) => toast.error(err.message || 'Failed to update sports complex'),
  });

const addSportMutation = useMutation({
    mutationFn: ({ facilityId, data }) =>
      api.post(`/api/v1/facilities/${facilityId}/sports`, data),
    onSuccess: () => {
      toast.success('Sport discipline added!');
      queryClient.invalidateQueries({ queryKey: ['admin-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['public-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['kiosk-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['admin-reports'] });
      setSportModalOpen(false);
      setNewSport({ name: '', description: '', monthly_price: '', start_time: '', end_time: '', operating_days: [0, 1, 2, 3, 4, 5], capacity: '' });
    },
    onError: (err) => toast.error(err.message || 'Failed to add sport'),
  });

const updateSportMutation = useMutation({
    mutationFn: ({ facilityId, sportId, data }) =>
      api.patch(`/api/v1/facilities/${facilityId}/sports/${sportId}`, data),
    onSuccess: () => {
      toast.success('Sport details updated.');
      queryClient.invalidateQueries({ queryKey: ['admin-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['public-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['kiosk-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['admin-reports'] });
      setSportBeingEdited(null);
    },
    onError: (err) => toast.error(err.message || 'Failed to update sport'),
  });

const scheduleSportMutation = useMutation({
    mutationFn: ({ sportId, schedule }) =>
      api.patch(`/api/v1/facilities/sports/${sportId}/schedule`, schedule),
    onSuccess: () => {
      toast.success('Daily sport schedule updated.');
      queryClient.invalidateQueries({ queryKey: ['admin-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['public-facilities'] });
      queryClient.invalidateQueries({ queryKey: ['kiosk-facilities'] });
      setScheduleSport(null);
    },
    onError: (err) => toast.error(err.message || 'Failed to update sport schedule'),
  });

return (
  <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 sm:px-6">
    <PageTitle
      title="Complexes & sports"
      subtitle="Create and edit sports complexes, sports, schedules, operating days, and seat capacities."
      action={isSuperAdmin ? (
        <Button variant="primary" size="sm" onClick={() => setFacilityModalOpen(true)}>
          <Plus className="w-4 h-4 mr-1.5" /> Add Sports Complex
        </Button>
      ) : null}
    />
{activeTab === 'facilities' && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {facilities.map((fac) => (
              <Card key={fac.id} className="border border-slate-200">
                <div className="flex items-start justify-between">
                  <div>
                    <h3 className="text-base font-bold text-slate-900">{fac.name}</h3>
                    <p className="text-xs text-slate-500 mt-0.5">{fac.address}</p>
                    <p className="text-xs text-slate-500 mt-0.5">{fac.contact_number ? `Contact: ${fac.contact_number}` : 'No contact number listed'}</p>
                    {isSuperAdmin && <p className="text-xs text-slate-600 mt-1">Managers: {fac.manager_names?.length ? fac.manager_names.join(', ') : 'None assigned'}</p>}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold px-2 py-1 rounded bg-slate-100 text-slate-700">
                      Cap: {fac.capacity || 'N/A'}
                    </span>
                    {(role === 'complex_manager' || isSuperAdmin) && (
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => {
                          setFacilityBeingEdited(fac);
                          setFacilityEditForm({
                            name: fac.name || '',
                            address: fac.address || '',
                            contact_number: fac.contact_number || '',
                            capacity: fac.capacity ?? '',
                            description: fac.description || ''
                          });
                        }}
                      >
                        <Pencil className="w-3.5 h-3.5" /> Edit details
                      </Button>
                    )}
                    {isSuperAdmin && (
                      <Button
                        size="sm"
                        variant="danger"
                        onClick={() => {
                          if (window.confirm(`Delete "${fac.name}" and all its sports, registrations, and attendance?`)) {
                            deleteFacilityMutation.mutate(fac.id);
                          }
                        }}
                        loading={deleteFacilityMutation.isPending}
                        aria-label={`Delete ${fac.name}`}
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </Button>
                    )}
                  </div>
                </div>

                <p className="text-xs text-slate-600 mt-2">{fac.description}</p>

                <div className="mt-4 pt-4 border-t border-slate-100">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-bold text-slate-700">
                      Sports ({fac.sports?.length || 0})
                    </span>
                    {isSuperAdmin && (
                      <button
                        onClick={() => {
                          setSelectedFacForSport(fac.id);
                          setSportModalOpen(true);
                        }}
                        className="text-xs text-blue-600 font-semibold hover:underline flex items-center gap-1"
                      >
                        <Plus className="w-3 h-3" /> Add Sport
                      </button>
                    )}
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {fac.sports?.map((sp) => (
                      <div
                        key={sp.id}
                        className="px-2.5 py-1.5 rounded-lg text-xs bg-slate-100 text-slate-800 border border-slate-200"
                      >
                        <span className="font-semibold">{sp.name}</span>
                        <span className="block text-[10px] text-slate-500 mt-0.5">
                          {formatPrice(sp.monthly_price)} / month
                        </span>
                        <span className="block text-[10px] text-slate-500 mt-0.5">
                          Capacity: {sp.capacity ?? 'Not limited'} · {sp.active_members_count ?? 0} seats used
                        </span>
                        <span className="block text-[10px] text-slate-500 mt-0.5">
                          Operating: {(sp.operating_days || []).map((day) => weekdayLabels[day]?.slice(0, 3)).filter(Boolean).join(', ') || 'Not set'}
                        </span>
                        <span className="block text-[10px] text-slate-500 mt-0.5">
                          {sp.start_time && sp.end_time
                            ? `${sp.start_time.slice(0, 5)}-${sp.end_time.slice(0, 5)} daily`
                            : 'Schedule not set'}
                        </span>
                        {(isSuperAdmin || role === 'complex_manager') && (
                          <div className="mt-1 flex gap-3">
                            <button
                              type="button"
                              onClick={() => {
                                setSportBeingEdited(sp);
                                setSportEditForm({
                                  name: sp.name || '',
                                  description: sp.description || '',
                                  monthly_price: sp.monthly_price ?? '',
                                  operating_days: sp.operating_days || [0, 1, 2, 3, 4, 5],
                                  capacity: sp.capacity ?? ''
                                });
                              }}
                              className="text-[10px] font-semibold text-blue-700 hover:underline"
                            >
                              Edit sport
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setScheduleSport(sp);
                                setSportSchedule({
                                  start_time: sp.start_time?.slice(0, 5) || '',
                                  end_time: sp.end_time?.slice(0, 5) || ''
                                });
                              }}
                              className="text-[10px] font-semibold text-blue-700 hover:underline"
                            >
                              Set schedule
                            </button>
                            {isSuperAdmin && (
                              <button
                                type="button"
                                onClick={() => {
                                  if (window.confirm(`Delete "${sp.name}" and all its registrations and attendance?`)) {
                                    deleteSportMutation.mutate({ facilityId: fac.id, sportId: sp.id });
                                  }
                                }}
                                className="text-[10px] font-semibold text-rose-700 hover:underline"
                              >
                                Delete sport
                              </button>
                            )}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              </Card>
            ))}
          </div>
        </div>
      )}
<Modal
        isOpen={facilityModalOpen}
        onClose={() => setFacilityModalOpen(false)}
        title="Add New Sports Complex"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createFacilityMutation.mutate({
              ...newFacility,
              contact_number: newFacility.contact_number.trim() || null,
              capacity: newFacility.capacity ? parseInt(newFacility.capacity, 10) : null,
            });
          }}
          className="space-y-4"
        >
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Complex Name</label>
            <input
              type="text"
              required
              value={newFacility.name}
              onChange={(e) => setNewFacility({ ...newFacility, name: e.target.value })}
              placeholder="e.g. Sardar Patel Stadium Sports Complex"
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Address & Ward</label>
            <input
              type="text"
              value={newFacility.address}
              onChange={(e) => setNewFacility({ ...newFacility, address: e.target.value })}
              placeholder="e.g. Navrangpura, Ahmedabad"
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Contact Number</label>
            <input
              type="tel"
              value={newFacility.contact_number}
              onChange={(e) => setNewFacility({ ...newFacility, contact_number: e.target.value })}
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Total Capacity</label>
            <input
              type="number"
              value={newFacility.capacity}
              onChange={(e) => setNewFacility({ ...newFacility, capacity: e.target.value })}
              placeholder="1500"
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Description</label>
            <textarea
              value={newFacility.description}
              onChange={(e) => setNewFacility({ ...newFacility, description: e.target.value })}
              rows={3}
              placeholder="Facilities overview..."
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <Button
            type="submit"
            variant="primary"
            loading={createFacilityMutation.isPending}
            className="w-full"
          >
            Create Complex
          </Button>
        </form>
      </Modal>
<Modal
        isOpen={Boolean(facilityBeingEdited)}
        onClose={() => setFacilityBeingEdited(null)}
        title="Edit Sports Complex"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!facilityBeingEdited) return;
            updateFacilityMutation.mutate({
              facilityId: facilityBeingEdited.id,
              data: {
                name: facilityEditForm.name.trim(),
                address: facilityEditForm.address.trim() || null,
                contact_number: facilityEditForm.contact_number.trim() || null,
                capacity: facilityEditForm.capacity === '' ? null : Number(facilityEditForm.capacity),
                description: facilityEditForm.description.trim() || null
              }
            });
          }}
          className="space-y-4"
        >
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Complex Name</label>
            <input
              type="text"
              required
              value={facilityEditForm.name}
              onChange={(e) => setFacilityEditForm({ ...facilityEditForm, name: e.target.value })}
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Address & Ward</label>
            <input
              type="text"
              value={facilityEditForm.address}
              onChange={(e) => setFacilityEditForm({ ...facilityEditForm, address: e.target.value })}
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Contact Number</label>
            <input
              type="tel"
              value={facilityEditForm.contact_number}
              onChange={(e) => setFacilityEditForm({ ...facilityEditForm, contact_number: e.target.value })}
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Total Capacity</label>
            <input
              type="number"
              min="0"
              step="1"
              value={facilityEditForm.capacity}
              onChange={(e) => setFacilityEditForm({ ...facilityEditForm, capacity: e.target.value })}
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Description</label>
            <textarea
              value={facilityEditForm.description}
              onChange={(e) => setFacilityEditForm({ ...facilityEditForm, description: e.target.value })}
              rows={3}
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <Button
            type="submit"
            variant="primary"
            loading={updateFacilityMutation.isPending}
            className="w-full"
          >
            Save Complex Details
          </Button>
        </form>
      </Modal>
<Modal
        isOpen={sportModalOpen}
        onClose={() => setSportModalOpen(false)}
        title="Add Sport Discipline"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            addSportMutation.mutate({
              facilityId: selectedFacForSport,
              data: {
                ...newSport,
                monthly_price: Number(newSport.monthly_price),
                capacity: newSport.capacity === '' ? null : Number(newSport.capacity)
              },
            });
          }}
          className="space-y-4"
        >
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Sport Name</label>
            <input
              type="text"
              required
              value={newSport.name}
              onChange={(e) => setNewSport({ ...newSport, name: e.target.value })}
              placeholder="e.g. Badminton, Swimming, Squash"
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Description</label>
            <textarea
              value={newSport.description}
              onChange={(e) => setNewSport({ ...newSport, description: e.target.value })}
              rows={3}
              placeholder="Courts, equipment specs, or training timings..."
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Monthly Membership Price (₹)</label>
            <input
              type="number"
              required
              min="0.01"
              step="0.01"
              value={newSport.monthly_price}
              onChange={(e) => setNewSport({ ...newSport, monthly_price: e.target.value })}
              placeholder="e.g. 1000"
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Daily Start Time</label>
              <input
                type="time"
                required
                value={newSport.start_time}
                onChange={(e) => setNewSport({ ...newSport, start_time: e.target.value })}
                className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Daily End Time</label>
              <input
                type="time"
                required
                value={newSport.end_time}
                onChange={(e) => setNewSport({ ...newSport, end_time: e.target.value })}
                className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
              />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Seat Capacity</label>
            <input
              type="number"
              min="1"
              value={newSport.capacity}
              onChange={(e) => setNewSport({ ...newSport, capacity: e.target.value })}
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
              placeholder="Leave empty for no limit"
            />
          </div>
          <fieldset>
            <legend className="mb-2 text-xs font-semibold text-slate-700">Operating Days</legend>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {weekdayLabels.map((day, index) => (
                <label key={day} className="flex items-center gap-2 text-xs">
                  <input
                    type="checkbox"
                    checked={newSport.operating_days.includes(index)}
                    onChange={(e) => setNewSport({
                      ...newSport,
                      operating_days: e.target.checked
                        ? [...newSport.operating_days, index].sort()
                        : newSport.operating_days.filter((value) => value !== index)
                    })}
                  />
                  {day}
                </label>
              ))}
            </div>
          </fieldset>
          <p className="text-[11px] text-slate-500">
            Attendance is available only within this daily window (India Standard Time).
          </p>
          <Button
            type="submit"
            variant="primary"
            loading={addSportMutation.isPending}
            className="w-full"
          >
            Add Sport
          </Button>
        </form>
      </Modal>
<Modal
        isOpen={Boolean(sportBeingEdited)}
        onClose={() => setSportBeingEdited(null)}
        title={`Edit ${sportBeingEdited?.name || 'Sport'}`}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!sportBeingEdited) return;
            const settingsChanged = (
              sportEditForm.name.trim() !== sportBeingEdited.name
              || (sportEditForm.description.trim() || '') !== (sportBeingEdited.description || '')
              || Number(sportEditForm.monthly_price) !== Number(sportBeingEdited.monthly_price)
              || Number(sportEditForm.capacity || 0) !== Number(sportBeingEdited.capacity || 0)
              || JSON.stringify([...sportEditForm.operating_days].sort()) !== JSON.stringify([...(sportBeingEdited.operating_days || [])].sort())
            );
            if (settingsChanged && sportBeingEdited.active_members_count > 0 && !window.confirm(`This change may affect ${sportBeingEdited.active_members_count} active member(s). Continue?`)) return;
            updateSportMutation.mutate({
              facilityId: sportBeingEdited.facility_id,
              sportId: sportBeingEdited.id,
              data: {
                name: sportEditForm.name.trim(),
                description: sportEditForm.description.trim() || null,
                monthly_price: Number(sportEditForm.monthly_price),
                capacity: sportEditForm.capacity === '' ? null : Number(sportEditForm.capacity),
                operating_days: sportEditForm.operating_days
              }
            });
          }}
          className="space-y-4"
        >
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Sport Name</label>
            <input
              type="text"
              required
              value={sportEditForm.name}
              onChange={(e) => setSportEditForm({ ...sportEditForm, name: e.target.value })}
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Description</label>
            <textarea
              value={sportEditForm.description}
              onChange={(e) => setSportEditForm({ ...sportEditForm, description: e.target.value })}
              rows={3}
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Monthly Membership Price (₹)</label>
            <input
              type="number"
              required
              min="0.01"
              step="0.01"
              value={sportEditForm.monthly_price}
              onChange={(e) => setSportEditForm({ ...sportEditForm, monthly_price: e.target.value })}
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Seat Capacity</label>
            <input
              type="number"
              min="1"
              value={sportEditForm.capacity}
              onChange={(e) => setSportEditForm({ ...sportEditForm, capacity: e.target.value })}
              className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
              placeholder="Leave empty for no limit"
            />
          </div>
          <fieldset>
            <legend className="mb-2 text-xs font-semibold text-slate-700">Operating Days</legend>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              {weekdayLabels.map((day, index) => (
                <label key={day} className="flex items-center gap-2 text-xs">
                  <input
                    type="checkbox"
                    checked={sportEditForm.operating_days.includes(index)}
                    onChange={(e) => setSportEditForm({
                      ...sportEditForm,
                      operating_days: e.target.checked
                        ? [...sportEditForm.operating_days, index].sort()
                        : sportEditForm.operating_days.filter((value) => value !== index)
                    })}
                  />
                  {day}
                </label>
              ))}
            </div>
          </fieldset>
          <Button
            type="submit"
            variant="primary"
            loading={updateSportMutation.isPending}
            className="w-full"
          >
            Save Sport Details
          </Button>
        </form>
      </Modal>
<Modal
        isOpen={Boolean(scheduleSport)}
        onClose={() => setScheduleSport(null)}
        title={`Set ${scheduleSport?.name || 'Sport'} Schedule`}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (sportSchedule.start_time >= sportSchedule.end_time) {
              toast.error('End time must be later than start time.');
              return;
            }
            if (scheduleSport?.active_members_count > 0 && !window.confirm(`This schedule change may affect ${scheduleSport.active_members_count} active member(s). Continue?`)) return;
            scheduleSportMutation.mutate({
              sportId: scheduleSport.id,
              schedule: sportSchedule
            });
          }}
          className="space-y-4"
        >
          <p className="text-xs text-slate-600">
            Set the daily attendance window in India Standard Time. New sessions must start and end on the same day.
          </p>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Start Time</label>
              <input
                type="time"
                required
                value={sportSchedule.start_time}
                onChange={(e) => setSportSchedule({ ...sportSchedule, start_time: e.target.value })}
                className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">End Time</label>
              <input
                type="time"
                required
                value={sportSchedule.end_time}
                onChange={(e) => setSportSchedule({ ...sportSchedule, end_time: e.target.value })}
                className="w-full px-3.5 py-2 border border-slate-200 rounded-xl text-sm"
              />
            </div>
          </div>
          <Button type="submit" variant="primary" loading={scheduleSportMutation.isPending} className="w-full">
            Save Daily Schedule
          </Button>
        </form>
      </Modal>
  </div>
);
}
