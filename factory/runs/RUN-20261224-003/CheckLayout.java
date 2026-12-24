import com.example.ui.layout.LayoutMode;
import com.example.ui.layout.WindowLayoutPolicy;

// Run with Java 17 against each arm's compiled Kotlin classes.
class CheckLayout {
    public static void main(String[] args) {
        float[][] sizes = {{599.75f,479.75f},{900,319.75f},{600,480},{599.75f,480}};
        LayoutMode[] expected = {LayoutMode.FLOAT,LayoutMode.FLOAT,LayoutMode.EXPANDED,LayoutMode.COMPACT};
        int failures = 0;
        for (int i=0; i<sizes.length; i++) {
            float w = sizes[i][0], h = sizes[i][1];
            LayoutMode actual = WindowLayoutPolicy.INSTANCE.resolve(w,h);
            System.out.printf("%.2f x %.2f expected %s got %s%n", w,h,expected[i],actual);
            if (actual != expected[i]) failures++;
        }
        if (failures != 0) throw new AssertionError(failures + " layout mismatches");
    }
}
