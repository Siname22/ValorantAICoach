import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink } from '@angular/router';
import { DemoLangService } from '../demo-lang.service';
import { DemoStateService } from '../demo-state.service';

@Component({
  selector: 'app-demo-final',
  standalone: true,
  imports: [RouterLink],
  templateUrl: './demo-final.component.html',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DemoFinalComponent {
  readonly i18n = inject(DemoLangService);
  readonly state = inject(DemoStateService);

  onReset(): void {
    void this.state.resetDemo();
  }
}
