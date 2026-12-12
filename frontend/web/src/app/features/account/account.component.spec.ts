import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideHttpClient, withXhr } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
import { ActivatedRoute, Router, provideRouter } from '@angular/router';
import { AccountComponent } from './account.component';
import { ApiClientService } from '../../core/api/api-client.service';
import { TokenService } from '../../core/auth/token.service';
import { ActivePlayerService } from '../../core/player/active-player.service';
import { of, Subject, throwError } from 'rxjs';

describe('AccountComponent', () => {
  let component: AccountComponent;
  let fixture: ComponentFixture<AccountComponent>;
  let apiSpy: jasmine.SpyObj<ApiClientService>;
  let tokenService: TokenService;

  beforeEach(async () => {
    sessionStorage.clear();
    apiSpy = jasmine.createSpyObj('ApiClientService', [
      'getAuthMe',
      'getLinkedAccounts',
      'postAuthLogin',
      'postAuthRegister',
      'linkAccount',
      'unlinkAccount',
      'deleteMe',
    ]);

    await TestBed.configureTestingModule({
      imports: [AccountComponent],
      providers: [
        provideHttpClient(withXhr()),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: ApiClientService, useValue: apiSpy },
      ],
    }).compileComponents();

    tokenService = TestBed.inject(TokenService);
    fixture = TestBed.createComponent(AccountComponent);
    component = fixture.componentInstance;
    fixture.detectChanges();
  });

  afterEach(() => {
    sessionStorage.clear();
  });

  it('should create the account component', () => {
    expect(component).toBeTruthy();
  });

  it('should render login and register tabs with proper aria-selected states', () => {
    const tabLogin: HTMLElement = fixture.nativeElement.querySelector('#tab-login');
    const tabRegister: HTMLElement = fixture.nativeElement.querySelector('#tab-register');

    expect(tabLogin).toBeTruthy();
    expect(tabRegister).toBeTruthy();
    expect(tabLogin.getAttribute('aria-selected')).toBe('true');
    expect(tabRegister.getAttribute('aria-selected')).toBe('false');
  });

  it('should switch between login and register modes', () => {
    component.setRegisterMode(true);
    fixture.detectChanges();

    const emailInput = fixture.nativeElement.querySelector('#auth-email');
    expect(emailInput).toBeTruthy();

    const tabRegister: HTMLElement = fixture.nativeElement.querySelector('#tab-register');
    expect(tabRegister.getAttribute('aria-selected')).toBe('true');
  });

  it('should handle login and load user profile on success', () => {
    apiSpy.postAuthLogin.and.returnValue(
      of({
        access_token: 'fake-jwt-token',
        token_type: 'bearer',
      })
    );
    apiSpy.getAuthMe.and.returnValue(
      of({
        id: 'user-1',
        username: 'testplayer',
        email: 'test@example.com',
        is_active: true,
        is_admin: false,
        riot_id: 'Test#123',
        created_at: '2026-01-01',
      })
    );
    apiSpy.getLinkedAccounts.and.returnValue(of([]));

    component.email = 'test@example.com';
    component.password = 'Secret123!';
    component.onSubmit();

    expect(apiSpy.postAuthLogin).toHaveBeenCalledWith({
      email: 'test@example.com',
      password: 'Secret123!',
    });
    expect(tokenService.hasToken()).toBeTrue();
  });

  it('rejects external or protocol-relative returnUrl after login', () => {
    const route = TestBed.inject(ActivatedRoute);
    const router = TestBed.inject(Router);
    const navSpy = spyOn(router, 'navigateByUrl');
    spyOn(route.snapshot.queryParamMap, 'get').and.returnValue('//evil.example/steal');

    apiSpy.postAuthLogin.and.returnValue(
      of({ access_token: 'fake-jwt-token', token_type: 'bearer' })
    );
    apiSpy.getAuthMe.and.returnValue(
      of({
        id: 'user-1',
        email: 'test@example.com',
        is_active: true,
        is_admin: false,
        created_at: '2026-01-01',
      })
    );
    apiSpy.getLinkedAccounts.and.returnValue(of([]));

    component.email = 'test@example.com';
    component.password = 'Secret123!';
    component.onSubmit();

    expect(navSpy).not.toHaveBeenCalled();
  });

  it('supports opening, cancelling, processing state, error handling, and confirmed account deletion', () => {
    const activePlayer = TestBed.inject(ActivePlayerService);
    const router = TestBed.inject(Router);
    const navSpy = spyOn(router, 'navigate');

    tokenService.setToken('token-user-a');
    activePlayer.set({ gameName: 'Alpha', tagLine: 'EU1', region: 'eu' });
    apiSpy.getAuthMe.and.returnValue(
      of({
        id: 'user-a',
        email: 'usera@example.test',
        is_active: true,
        is_admin: false,
        created_at: '2026-01-01',
      })
    );
    apiSpy.getLinkedAccounts.and.returnValue(of([]));
    component.ngOnInit();
    fixture.detectChanges();

    // Open confirmation panel
    const openBtn: HTMLButtonElement = fixture.nativeElement.querySelector(
      '[data-testid="delete-account-open-btn"]'
    );
    expect(openBtn).toBeTruthy();
    openBtn.click();
    fixture.detectChanges();

    const panel = fixture.nativeElement.querySelector(
      '[data-testid="delete-account-confirm-panel"]'
    );
    expect(panel).toBeTruthy();
    const confirmBtn: HTMLButtonElement = fixture.nativeElement.querySelector(
      '[data-testid="delete-account-confirm-btn"]'
    );
    expect(confirmBtn.disabled).toBeTrue();

    // Cancel without calling deleteMe
    const cancelBtn: HTMLButtonElement = fixture.nativeElement.querySelector(
      '[data-testid="delete-account-cancel-btn"]'
    );
    cancelBtn.click();
    fixture.detectChanges();
    expect(apiSpy.deleteMe).not.toHaveBeenCalled();
    expect(
      fixture.nativeElement.querySelector('[data-testid="delete-account-confirm-panel"]')
    ).toBeNull();

    // Re-open, acknowledge, and handle 503 error without wiping active session
    component.openDeleteConfirm();
    component.deleteAcknowledged.set(true);
    fixture.detectChanges();
    apiSpy.deleteMe.and.returnValue(throwError(() => ({ status: 503 })));
    component.confirmDeleteAccount();
    fixture.detectChanges();

    expect(component.deleteError()).toContain('almacenamiento persistente');
    expect(tokenService.hasToken()).toBeTrue();

    // Confirmed deletion in flight -> processing state -> success clears state and redirects
    const pending = new Subject<{ status: string }>();
    apiSpy.deleteMe.and.returnValue(pending);
    component.confirmDeleteAccount();
    fixture.detectChanges();
    expect(component.deletingAccount()).toBeTrue();
    expect(fixture.nativeElement.textContent).toContain('Eliminando cuenta...');

    pending.next({ status: 'deleted' });
    pending.complete();
    fixture.detectChanges();

    expect(component.deletingAccount()).toBeFalse();
    expect(tokenService.hasToken()).toBeFalse();
    expect(activePlayer.player()).toBeNull();
    expect(sessionStorage.getItem('val_coach_auth_token')).toBeNull();
    expect(sessionStorage.getItem('val_coach_active_player')).toBeNull();
    expect(component.user()).toBeNull();
    expect(component.successMessage()).toContain('eliminada correctamente');
    expect(navSpy).toHaveBeenCalledWith(['/cuenta'], {
      queryParams: {},
      replaceUrl: true,
    });
  });
});
