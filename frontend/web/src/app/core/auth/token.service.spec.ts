import { TestBed } from '@angular/core/testing';
import { TokenService } from './token.service';
import { ActivePlayerService } from '../player/active-player.service';

describe('TokenService', () => {
  let service: TokenService;

  beforeEach(() => {
    sessionStorage.clear();
    TestBed.configureTestingModule({});
    service = TestBed.inject(TokenService);
  });

  afterEach(() => {
    sessionStorage.clear();
  });

  it('should be created and initial state should be unauthenticated', () => {
    expect(service).toBeTruthy();
    expect(service.hasToken()).toBeFalse();
    expect(service.getToken()).toBeNull();
  });

  it('should store token and update reactive signal and sessionStorage', () => {
    // Generate a valid mock JWT payload with future expiration
    const header = btoa(JSON.stringify({ alg: 'HS256', typ: 'JWT' }));
    const exp = Math.floor(Date.now() / 1000) + 3600;
    const payload = btoa(JSON.stringify({ sub: 'testuser', is_admin: true, exp }));
    const mockToken = `${header}.${payload}.mockSignature`;

    service.setToken(mockToken);

    expect(service.hasToken()).toBeTrue();
    expect(service.getToken()).toBe(mockToken);
    expect(service.isAuthenticated()).toBeTrue();
    expect(service.currentUserSub()).toBe('testuser');
    expect(service.isAdmin()).toBeTrue();
    expect(service.isExpired()).toBeFalse();
  });

  it('should clear token and update state', () => {
    service.setToken('dummy.token.123');
    const activePlayer = TestBed.inject(ActivePlayerService);
    activePlayer.set({ gameName: 'Alpha', tagLine: 'TAG', region: 'eu' });
    expect(service.hasToken()).toBeTrue();

    service.clearToken();
    expect(service.hasToken()).toBeFalse();
    expect(service.getToken()).toBeNull();
    expect(activePlayer.player()).toBeNull();
    expect(new ActivePlayerService().player()).toBeNull();
  });

  it('discards the selected player when restoring an expired session', () => {
    const activePlayer = TestBed.inject(ActivePlayerService);
    activePlayer.set({ gameName: 'Alpha', tagLine: 'TAG', region: 'eu' });
    const payload = btoa(JSON.stringify({ sub: 'user-a', exp: 1 }));
    sessionStorage.setItem('val_coach_auth_token', `header.${payload}.signature`);

    const restored = TestBed.runInInjectionContext(() => new TokenService());

    expect(restored.hasToken()).toBeFalse();
    expect(activePlayer.player()).toBeNull();
    expect(new ActivePlayerService().player()).toBeNull();
  });

  it('clears the selected player when signing out between user sessions', () => {
    const activePlayer = TestBed.inject(ActivePlayerService);
    service.setToken('token-user-a');
    activePlayer.set({ gameName: 'Alpha', tagLine: 'EU1', region: 'eu' });
    expect(activePlayer.player()?.gameName).toBe('Alpha');

    service.clearToken();
    service.setToken('token-user-b');
    expect(service.getToken()).toBe('token-user-b');
    expect(activePlayer.player()).toBeNull();
    expect(sessionStorage.getItem('val_coach_active_player')).toBeNull();
  });
});
