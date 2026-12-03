import { useNavigate } from 'react-router';

import { useMe } from '@/api/me';
import { useAuth } from '@/auth/AuthContext';

export function UserMenu() {
  const { logout } = useAuth();
  const { data: user } = useMe();
  const navigate = useNavigate();

  return (
    <div className="flex items-center gap-3 text-sm">
      {user && <span className="text-stone-300">{user.display_name ?? user.email}</span>}
      <button
        type="button"
        className="rounded border border-stone-600 px-2 py-1 text-stone-200 hover:bg-stone-800"
        onClick={() => {
          void logout().then(() => navigate('/login', { replace: true }));
        }}
      >
        Sign out
      </button>
    </div>
  );
}
