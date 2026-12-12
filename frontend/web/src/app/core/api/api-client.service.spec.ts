import { TestBed } from '@angular/core/testing';
import { provideHttpClient, withXhr } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ApiClientService } from './api-client.service';

describe('ApiClientService legacy login adapter', () => {
  let service: ApiClientService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(withXhr()), provideHttpClientTesting()],
    });
    service = TestBed.inject(ApiClientService);
    http = TestBed.inject(HttpTestingController);
  });
  afterEach(() => http.verify());

  const cases = [
    { name: 'email only', body: { email: 'a@example.test' }, email: 'a@example.test' },
    {
      name: 'legacy username alias',
      body: { username: 'a@example.test' },
      email: 'a@example.test',
    },
    {
      name: 'equal fields',
      body: { email: 'a@example.test', username: 'a@example.test' },
      email: 'a@example.test',
    },
    {
      name: 'different fields',
      body: { email: 'a@example.test', username: 'b@example.test' },
      email: 'a@example.test',
    },
    {
      name: 'empty email does not select another identity',
      body: { email: '', username: 'b@example.test' },
      email: '',
    },
    { name: 'missing identity', body: {}, email: '' },
    {
      name: 'invalid email stays available for server validation',
      body: { email: 'invalid', username: 'b@example.test' },
      email: 'invalid',
    },
  ];
  for (const sample of cases) {
    it(sample.name, () => {
      service.postAuthLogin({ ...sample.body, password: 'synthetic-password' }).subscribe();
      const request = http.expectOne('/v1/auth/login');
      expect(request.request.method).toBe('POST');
      expect(request.request.body).toEqual({ email: sample.email, password: 'synthetic-password' });
      request.flush({ access_token: 'synthetic', token_type: 'bearer' });
    });
  }
  it('passes validation errors back to the caller for empty credentials', () => {
    let status: number | undefined;
    service.postAuthLogin({}).subscribe({
      error: (error) => {
        status = error.status;
      },
    });
    const request = http.expectOne('/v1/auth/login');
    expect(request.request.body).toEqual({ email: '', password: '' });
    request.flush(
      { detail: 'Invalid credentials' },
      { status: 422, statusText: 'Unprocessable Entity' }
    );
    expect(status).toBe(422);
  });
});
