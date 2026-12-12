import { HttpInterceptorFn } from '@angular/common/http';
import { throwError } from 'rxjs';

/** Fail-closed HTTP guard: zero network requests can leave the synthetic DEMO-02 build. */
export const demoBlockAllHttpInterceptor: HttpInterceptorFn = (request) =>
  throwError(() => new Error(`Demo HTTP request blocked: ${request.method} ${request.url}`));
