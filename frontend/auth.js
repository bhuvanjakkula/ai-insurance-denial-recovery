(function () {
  const $ = id => document.getElementById(id);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const params = new URLSearchParams(location.search);
  const plan = params.get('plan');
  let resetToken = params.get('token') || '';
  let mode = location.pathname === '/signup'
    ? 'signup'
    : location.pathname === '/forgot-password'
      ? 'forgot'
      : location.pathname === '/reset-password'
        ? 'reset'
        : 'signin';

  function setMode(m, opts = {}) {
    mode = m;
    const isSignin = m === 'signin';
    const isSignup = m === 'signup';
    const isForgot = m === 'forgot';
    const isReset = m === 'reset';

    $('tabSignin').classList.toggle('active', isSignin);
    $('tabSignup').classList.toggle('active', isSignup);
    $('signupOnly').style.display = isSignup ? '' : 'none';
    $('signupTerms').style.display = isSignup ? '' : 'none';
    $('emailGroup').style.display = isReset ? 'none' : '';
    $('passwordGroup').style.display = isForgot ? 'none' : '';
    $('confirmPasswordGroup').style.display = isReset ? '' : 'none';
    $('linkForgotPw').style.display = isSignin ? '' : 'none';
    $('pwMeter').style.display = (isSignup || isReset) ? '' : 'none';
    $('backToSigninRow').style.display = (isForgot || isReset) ? '' : 'none';
    if ($('btnOwnerQuick')) $('btnOwnerQuick').parentElement.style.display = (isSignin || isSignup) ? '' : 'none';

    $('lblPassword').textContent = isReset ? 'New Password' : 'Password';
    $('fPassword').autocomplete = (isSignup || isReset) ? 'new-password' : 'current-password';
    $('fPassword').placeholder = isReset ? 'Enter your new strong password' : '';

    if (isSignup) {
      $('authTitle').textContent = 'Start your 3-month free trial';
      $('btnSubmit').textContent = 'Create account — free for 3 months';
      $('pwHint').textContent = 'At least 10 characters, with 3 of: lowercase, uppercase, number, symbol.';
      document.title = 'Start your free trial | MedRecover AI';
      history.replaceState(null, '', '/signup' + (plan ? '?plan=' + encodeURIComponent(plan) : ''));
    } else if (isForgot) {
      $('authTitle').textContent = 'Reset your password';
      $('btnSubmit').textContent = 'Send update password link';
      $('pwHint').textContent = '';
      document.title = 'Forgot password | MedRecover AI';
      history.replaceState(null, '', '/forgot-password');
    } else if (isReset) {
      $('authTitle').textContent = 'Set a new password';
      $('btnSubmit').textContent = 'Update password';
      $('pwHint').textContent = 'At least 10 characters, with 3 of: lowercase, uppercase, number, symbol.';
      document.title = 'Reset password | MedRecover AI';
      if (resetToken) history.replaceState(null, '', '/reset-password?token=' + encodeURIComponent(resetToken));
    } else {
      $('authTitle').textContent = 'Welcome back';
      $('btnSubmit').textContent = 'Sign in';
      $('pwHint').textContent = '';
      document.title = 'Sign in | MedRecover AI';
      history.replaceState(null, '', '/signin' + (plan ? '?plan=' + encodeURIComponent(plan) : ''));
    }

    $('authError').textContent = '';
    if (!opts.keepSuccess) {
      $('authSuccess').style.display = 'none';
      $('authSuccess').innerHTML = '';
    }
    if ($('pwMatchHint')) $('pwMatchHint').textContent = '';
    $('btnSubmit').disabled = false;
  }

  function strength(pw) {
    let s = 0;
    if (pw.length >= 10) s++;
    if (pw.length >= 14) s++;
    [/[a-z]/, /[A-Z]/, /[0-9]/, /[^A-Za-z0-9]/].forEach(r => { if (r.test(pw)) s++; });
    return Math.min(4, Math.floor(s * 4 / 6));
  }

  function checkMatch() {
    if (mode !== 'reset') return;
    const p1 = $('fPassword').value;
    const p2 = $('fConfirmPassword').value;
    if (!p2) {
      $('pwMatchHint').textContent = '';
      return;
    }
    if (p1 === p2) {
      $('pwMatchHint').textContent = '✓ Passwords match';
      $('pwMatchHint').style.color = '#34d399';
    } else {
      $('pwMatchHint').textContent = '✕ Passwords do not match';
      $('pwMatchHint').style.color = '#fb7185';
    }
  }

  $('fPassword').addEventListener('input', e => {
    const lvl = strength(e.target.value);
    const bar = $('pwMeter').firstElementChild;
    bar.style.width = (lvl * 25) + '%';
    bar.style.background = ['#fb7185', '#fb7185', '#f59e0b', '#34d399', '#34d399'][lvl];
    checkMatch();
  });
  $('fConfirmPassword')?.addEventListener('input', checkMatch);

  $('btnShowPw').addEventListener('click', () => {
    const f = $('fPassword'), show = f.type === 'password';
    f.type = show ? 'text' : 'password';
    $('btnShowPw').textContent = show ? 'Hide' : 'Show';
  });
  $('btnShowConfirmPw')?.addEventListener('click', () => {
    const f = $('fConfirmPassword'), show = f.type === 'password';
    f.type = show ? 'text' : 'password';
    $('btnShowConfirmPw').textContent = show ? 'Hide' : 'Show';
  });

  $('tabSignin').addEventListener('click', () => setMode('signin'));
  $('tabSignup').addEventListener('click', () => setMode('signup'));
  $('linkForgotPw')?.addEventListener('click', e => { e.preventDefault(); setMode('forgot'); });
  $('linkBackSignin')?.addEventListener('click', e => { e.preventDefault(); setMode('signin'); });

  $('linkDemo').addEventListener('click', e => {
    e.preventDefault();
    sessionStorage.setItem('denial_demo_key', 'change-me-for-local-demo');
    location.replace('/');
  });

  $('fEmail').addEventListener('input', e => {
    const isOwner = e.target.value.trim().toLowerCase() === 'bhuvanjakkula@gmail.com';
    if (isOwner && mode === 'signin') {
      $('btnSubmit').textContent = '⚡ Sign in as Bhuvan (Passwordless Owner)';
      $('pwHint').textContent = 'Owner access detected: no password required.';
    } else if (mode === 'signin') {
      $('btnSubmit').textContent = 'Sign in';
      $('pwHint').textContent = '';
    }
  });

  function clientCheck() {
    if (mode === 'forgot') {
      const email = $('fEmail').value.trim();
      if (!/^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(email)) return 'Enter your registered e-mail address.';
      return '';
    }
    if (mode === 'reset') {
      if (!resetToken) return 'Missing reset token. Please request a new password reset link.';
      const p1 = $('fPassword').value;
      const p2 = $('fConfirmPassword').value;
      if (p1.length < 10) return 'New password must be at least 10 characters.';
      if (p1 !== p2) return 'New password and confirmation password do not match.';
      return '';
    }
    const email = $('fEmail').value.trim();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]{2,}$/.test(email)) return 'Enter a valid e-mail address.';
    if (email.toLowerCase() === 'bhuvanjakkula@gmail.com') return '';
    if (!$('fPassword').value) return 'Enter your password.';
    if (mode === 'signup') {
      if (!/^\+?[0-9 ()\-.]{8,20}$/.test($('fMobile').value.trim())) return 'Enter your mobile number with country code, e.g. +14155550123.';
      if ($('fPassword').value.length < 10) return 'Password must be at least 10 characters.';
    }
    return '';
  }

  $('authForm').addEventListener('submit', async e => {
    e.preventDefault();
    const err = clientCheck();
    $('authError').textContent = err;
    if (err) return;
    const btn = $('btnSubmit');
    btn.disabled = true;

    try {
      if (mode === 'forgot') {
        const res = await fetch('/api/auth/forgot-password', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email: $('fEmail').value.trim() }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          $('authError').textContent = typeof data.detail === 'string' ? data.detail : 'Could not process request.';
          btn.disabled = false;
          return;
        }
        const okBox = $('authSuccess');
        okBox.style.display = 'block';
        if (data.reset_url) {
          const urlObj = new URL(data.reset_url, location.origin);
          const tok = urlObj.searchParams.get('token') || '';
          okBox.innerHTML = `${esc(data.message)}<br><a href="${esc(data.reset_url)}" id="btnOpenResetLink" class="btn btn-primary btn-sm" style="display:inline-block; margin-top:8px; text-decoration:none; color:#fff;">🔐 Open Update Password Link →</a>`;
          $('btnOpenResetLink')?.addEventListener('click', ev => {
            ev.preventDefault();
            resetToken = tok;
            $('fPassword').value = '';
            $('fConfirmPassword').value = '';
            setMode('reset');
          });
        } else {
          okBox.textContent = data.message || 'Password reset link sent to your registered email.';
        }
        btn.disabled = false;
        return;
      }

      if (mode === 'reset') {
        const res = await fetch('/api/auth/reset-password', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            token: resetToken,
            new_password: $('fPassword').value,
            confirm_password: $('fConfirmPassword').value,
          }),
        });
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          $('authError').textContent = typeof data.detail === 'string' ? data.detail : 'Could not update password.';
          btn.disabled = false;
          return;
        }
        $('fPassword').value = '';
        $('fConfirmPassword').value = '';
        resetToken = '';
        const okBox = $('authSuccess');
        okBox.style.display = 'block';
        okBox.textContent = data.message || 'Password updated! Sign in with your new password.';
        setMode('signin', { keepSuccess: true });
        return;
      }

      const body = { email: $('fEmail').value.trim(), password: $('fPassword').value };
      if (mode === 'signup') {
        body.mobile = $('fMobile').value.trim();
        body.name = $('fName').value.trim();
        body.clinic_name = $('fClinic').value.trim();
      }
      const res = await fetch('/api/auth/' + mode, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body)
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        $('authError').textContent = typeof data.detail === 'string' ? data.detail : 'Check your details and try again.';
        btn.disabled = false;
        return;
      }
      $('fPassword').value = '';
      sessionStorage.removeItem('denial_demo_key');
      location.replace(plan && mode === 'signup' ? '/pricing?welcome=1&plan=' + encodeURIComponent(plan) : '/');
    } catch (ex) {
      $('authError').textContent = 'Network error. Is the server running?';
      btn.disabled = false;
    }
  });

  setMode(mode);
})();
