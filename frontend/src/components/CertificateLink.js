import { useState } from 'react';
import toast from 'react-hot-toast';
import { api } from '../services/api';
import Button from './Button';

export default function CertificateLink({ endpoint }) {
  const [url, setUrl] = useState('');
  const [busy, setBusy] = useState(false);

  const openCertificate = async () => {
    if (url) {
      window.open(url, '_blank', 'noopener,noreferrer');
      return;
    }

    setBusy(true);
    try {
      const blob = await api.getBlob(endpoint);
      const objectUrl = URL.createObjectURL(blob);
      setUrl(objectUrl);
      window.open(objectUrl, '_blank', 'noopener,noreferrer');
    } catch (error) {
      toast.error(error.message || 'Could not open the certificate.');
    } finally {
      setBusy(false);
    }
  };

  return <Button variant="outline" size="sm" onClick={openCertificate} loading={busy}>View certificate</Button>;
}
