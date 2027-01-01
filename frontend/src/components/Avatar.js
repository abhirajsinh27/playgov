import React from 'react';

export default function Avatar({ name = '', size = 'md', className = '' }) {
  const getInitials = (str) => {
    if (!str) return 'U';
    const parts = str.trim().split(' ');
    if (parts.length >= 2) {
      return (parts[0][0] + parts[1][0]).toUpperCase();
    }
    return str.slice(0, 2).toUpperCase();
  };

  const sizes = {
    sm: 'w-7 h-7 text-xs',
    md: 'w-9 h-9 text-sm',
    lg: 'w-12 h-12 text-base font-semibold',
  };

  // Generate deterministic pastel background from name
  const colors = [
    'bg-blue-600 text-white',
    'bg-teal-600 text-white',
    'bg-indigo-600 text-white',
    'bg-amber-600 text-white',
    'bg-emerald-600 text-white',
  ];
  const charCodeSum = (name || '').split('').reduce((acc, char) => acc + char.charCodeAt(0), 0);
  const colorClass = colors[charCodeSum % colors.length];

  return (
    <div
      className={`inline-flex items-center justify-center rounded-full font-bold shadow-sm select-none shrink-0 ${sizes[size]} ${colorClass} ${className}`}
    >
      {getInitials(name)}
    </div>
  );
}
