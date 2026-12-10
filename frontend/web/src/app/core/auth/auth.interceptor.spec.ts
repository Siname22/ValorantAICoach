import { TestBed } from '@angular/core/testing';
import {
  HttpClient,
  provideHttpClient,
  withInterceptors,
} from '@angular/common/http';
import {
  HttpTestingController,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { Router } from '@angular/router';
import { authInterceptor } from './auth.interceptor';
import { errorInterceptor } from './error.interceptor';
import { TokenService } from './token.service';

describe('Auth & Error Interceptors', () => {
  let http: HttpClient;
  let httpMock: HttpTestingController;
  let tokens: TokenService;
  let routerSpy: jasmine.SpyObj<Router>;

  beforeEach(() => {
    sessionStorage.clear();
    routerSpy = jasmine.createSpyObj('Router', ['navigate'], {
      url: '/partidas',
    });

    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(
          withInterceptors([authInterceptor, errorInterceptor])
        ),
        provideHttpClientTesting(),
        { provide: Router, useValue: routerSpy },
      ],
    });

    tokens = TestBed.inject(TokenService);
    http = TestBed.inject(HttpClient);
    httpMock = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    httpMock.verify();
    sessionStorage.clear();
  });

  it('should attach Bearer token to request headers when token is present', () => {
    tokens.setToken('mock-token-xyz');

    http.get('/api/test').subscribe();

    const req = httpMock.expectOne('/api/test');
    expect(req.request.headers.get('Authorization')).toBe('Bearer mock-token-xyz');
    req.flush({});
  });

  it('should not attach Authorization header when token is null', () => {
    tokens.clearToken();

    http.get('/api/test').subscribe();

    const req = httpMock.expectOne('/api/test');
    expect(req.request.headers.has('Authorization')).toBeFalse();
    req.flush({});
  });

  it('discards the previous player response after logout', () => {
    tokens.setToken('session-a');
    const display = jasmine.createSpy('display');
    http.get('/api/me').subscribe(display);
    const pending = httpMock.expectOne('/api/me');
    tokens.clearToken();
    pending.flush({ id: 'previous-user' });
    expect(display).not.toHaveBeenCalled();
  });

  it('discards an old response even if a new login issued the same token', () => {
    tokens.setToken('same-token');
    const display = jasmine.createSpy('display');
    http.get('/api/me').subscribe(display);
    const pending = httpMock.expectOne('/api/me');
    tokens.clearToken();
    tokens.setToken('same-token');
    pending.flush({ id: 'previous-user' });
    expect(display).not.toHaveBeenCalled();
  });

  it('keeps the new session when an earlier request finishes with 401', () => {
    tokens.setToken('session-a');
    const showError = jasmine.createSpy('showError');
    http.get('/api/me').subscribe({ error: showError });
    const pending = httpMock.expectOne('/api/me');
    tokens.setToken('session-b');
    pending.flush({}, { status: 401, statusText: 'Unauthorized' });
    expect(tokens.getToken()).toBe('session-b');
    expect(routerSpy.navigate).not.toHaveBeenCalled();
    expect(showError).not.toHaveBeenCalled();
  });

  it('should clear token and redirect to /cuenta on 401 Unauthorized', () => {
    tokens.setToken('mock-expired-token');

    http.get('/api/protected').subscribe({
      next: () => fail('Should have failed with 401'),
      error: (err) => {
        expect(err.status).toBe(401);
      },
    });

    const req = httpMock.expectOne('/api/protected');
    req.flush({ detail: 'Unauthorized' }, { status: 401, statusText: 'Unauthorized' });

    expect(tokens.getToken()).toBeNull();
    expect(routerSpy.navigate).toHaveBeenCalledWith(['/cuenta'], {
      queryParams: { returnUrl: '/partidas' },
    });
  });
});
