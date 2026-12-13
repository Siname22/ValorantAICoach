import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DemoLangService } from '../demo-lang.service';
import { DemoStateService } from '../demo-state.service';
import { DemoProfileKey } from '../synthetic-demo-api.service';

@Component({
  selector: 'app-demo-profile',
  standalone: true,
  imports: [RouterLink],
  templateUrl: './demo-profile.component.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoProfileComponent {
  readonly i18n = inject(DemoLangService);
  readonly state = inject(DemoStateService);

  readonly profileKeys = ['a', 'b'] as const;

  choose(key: DemoProfileKey): void {
    void this.state.selectProfile(key);
  }
}
